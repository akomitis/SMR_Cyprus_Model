"""Parsers for official 2025 PV curtailment PDF, CSV, and Excel files."""

from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any

import pandas as pd
import pdfplumber

from .config import normalize_text
from .logging_utils import setup_logger

logger = setup_logger(__name__)

STANDARD_CURTAILMENT_COLUMNS = [
    "date",
    "start_time",
    "end_time",
    "instruction_from_tsoc",
    "reason",
    "estimated_pv_energy_mwh",
    "curtailed_pv_energy_mwh",
    "curtailment_percentage",
    "ripple_cutoff_energy_mwh",
    "iot_cutoff_energy_mwh",
    "source_page",
    "source_file",
]

_LABEL_PATTERNS = {
    "date": [
        r"date\s+of\s+curtailment\s*:?\s*([0-9]{1,2}[./-][0-9]{1,2}[./-][0-9]{2,4})",
    ],
    "start_time": [
        r"start\s+of\s+curtailment\s*:?\s*([^\n\r]+?)(?=\s+(?:end\s+of\s+curtailment|instruction\s+from\s+tsoc|reason\s+of\s+curtailment|total\s+estimated\s+energy))",
    ],
    "end_time": [
        r"end\s+of\s+curtailment\s*:?\s*([^\n\r]+?)(?=\s+(?:instruction\s+from\s+tsoc|reason\s+of\s+curtailment|total\s+estimated\s+energy))",
    ],
    "instruction_from_tsoc": [
        r"instruction\s+from\s+tsoc\s*:?\s*([^\n\r]+?)(?=\s+reason\s+of\s+curtailment|\s+total\s+estimated\s+energy)",
    ],
    "reason": [
        r"reason\s+of\s+curtailment\s*:?\s*([^\n\r]+?)(?=\s+total\s+estimated\s+energy)",
    ],
    "estimated_pv_energy_mwh": [
        r"total\s+estimated\s+energy\s+of\s+the\s+day\s*:?\s*([0-9]+(?:[.,][0-9]+)?)\s*mwh",
    ],
    "curtailed_pv_energy_mwh": [
        r"total\s+estimated\s+curtailed\s+energy\s*:?\s*([0-9]+(?:[.,][0-9]+)?)\s*mwh",
    ],
    "curtailment_percentage": [
        r"(?:percentage\s+of\s+curtailed\s+energy|estimated\s+percentage\s+of\s+curtailed\s+energy)\s*:?\s*([0-9]+(?:[.,][0-9]+)?)\s*%",
    ],
    "ripple_cutoff_energy_mwh": [
        r"total\s+est\.?\s+energy\s+of\s+the\s+cut-?off\s+pv\s+systems\s+using\s+ripple\s*:?\s*([0-9]+(?:[.,][0-9]+)?)\s*mwh",
    ],
    "iot_cutoff_energy_mwh": [
        r"total\s+est\.?\s+energy\s+of\s+the\s+cut-?off\s+pv\s+systems\s+using\s+iot\s*:?\s*([0-9]+(?:[.,][0-9]+)?)\s*mwh",
    ],
}

_COLUMN_ALIASES = {
    "date": ["date", "date of curtailment"],
    "start_time": ["start time", "start_of_curtailment", "start of curtailment"],
    "end_time": ["end time", "end_of_curtailment", "end of curtailment"],
    "instruction_from_tsoc": ["instruction from tsoc", "tsoc instruction"],
    "reason": ["reason", "reason of curtailment"],
    "estimated_pv_energy_mwh": ["estimated pv energy", "total estimated energy", "estimated_pv_energy_mwh", "total estimated energy of the day"],
    "curtailed_pv_energy_mwh": ["curtailed pv energy", "curtailed_pv_energy_mwh", "total estimated curtailed energy"],
    "curtailment_percentage": ["curtailment percentage", "curtailment rate", "percentage of curtailed energy", "estimated percentage of curtailed energy"],
    "ripple_cutoff_energy_mwh": ["ripple", "ripple cutoff energy", "ripple_cutoff_energy_mwh"],
    "iot_cutoff_energy_mwh": ["iot", "iot cutoff energy", "iot_cutoff_energy_mwh"],
    "source_page": ["source page", "page"],
}


def _reset_if_seekable(file_input: Any) -> Any:
    if hasattr(file_input, "seek"):
        file_input.seek(0)
    return file_input


def _resolve_filename(file_input: Any, filename: str | None = None) -> str:
    if filename:
        return filename
    if isinstance(file_input, (str, Path)):
        return Path(file_input).name
    if hasattr(file_input, "name"):
        return Path(str(file_input.name)).name
    return "uploaded_curtailment_file"


def _read_bytes(file_input: Any) -> bytes:
    if isinstance(file_input, (str, Path)):
        return Path(file_input).read_bytes()
    if hasattr(file_input, "getvalue"):
        return file_input.getvalue()
    if hasattr(file_input, "read"):
        _reset_if_seekable(file_input)
        data = file_input.read()
        _reset_if_seekable(file_input)
        return data
    raise TypeError("Unsupported file input for curtailment parsing.")


def _to_float(value: object) -> float | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).strip()
    if not text:
        return None
    match = re.search(r"[-+]?[0-9]+(?:[.,][0-9]+)?", text)
    if not match:
        return None
    return float(match.group(0).replace(",", "."))


def _coerce_date(series: pd.Series) -> pd.Series:
    return pd.to_datetime(series, errors="coerce", dayfirst=True)


def _normalise_columns(df: pd.DataFrame) -> pd.DataFrame:
    rename_map: dict[str, str] = {}
    for column in df.columns:
        norm_col = normalize_text(column)
        for target, aliases in _COLUMN_ALIASES.items():
            if any(alias in norm_col for alias in aliases):
                rename_map[column] = target
                break
    result = df.rename(columns=rename_map).copy()
    for col in STANDARD_CURTAILMENT_COLUMNS:
        if col not in result.columns:
            result[col] = pd.NA
    result = result[STANDARD_CURTAILMENT_COLUMNS]
    result["date"] = _coerce_date(result["date"])
    for col in ["estimated_pv_energy_mwh", "curtailed_pv_energy_mwh", "curtailment_percentage", "ripple_cutoff_energy_mwh", "iot_cutoff_energy_mwh", "source_page"]:
        result[col] = result[col].apply(_to_float)
    result = result.sort_values("date").reset_index(drop=True)
    return result


def parse_curtailment_csv(file_input: Any) -> pd.DataFrame:
    data = _read_bytes(file_input)
    df = pd.read_csv(io.BytesIO(data))
    return _normalise_columns(df)


def parse_curtailment_excel(file_input: Any, filename: str | None = None) -> pd.DataFrame:
    if isinstance(file_input, (str, Path)):
        engine = "xlrd" if Path(file_input).suffix.lower() == ".xls" else "openpyxl"
        df = pd.read_excel(file_input, engine=engine)
    else:
        data = io.BytesIO(_read_bytes(file_input))
        engine = "xlrd" if filename and filename.lower().endswith(".xls") else "openpyxl"
        df = pd.read_excel(data, engine=engine)
    return _normalise_columns(df)


def _extract_pattern(text: str, patterns: list[str]) -> str | None:
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE | re.DOTALL)
        if match:
            return " ".join(match.group(1).split()).strip()
    return None


def parse_curtailment_pdf(file_input: Any, filename: str | None = None) -> pd.DataFrame:
    source_file = _resolve_filename(file_input, filename)
    rows: list[dict[str, Any]] = []
    warnings: list[str] = []
    pdf_stream = io.BytesIO(_read_bytes(file_input))
    with pdfplumber.open(pdf_stream) as pdf:
        page_count = len(pdf.pages)
        for page_number, page in enumerate(pdf.pages, start=1):
            text = page.extract_text() or ""
            compact = " ".join(text.split())
            if not compact:
                warnings.append(f"Page {page_number}: no text extracted.")
                continue
            row: dict[str, Any] = {"source_page": page_number, "source_file": source_file}
            for key, patterns in _LABEL_PATTERNS.items():
                row[key] = _extract_pattern(compact, patterns)
            if row.get("date") is None and row.get("curtailed_pv_energy_mwh") is None:
                warnings.append(f"Page {page_number}: key curtailment fields were not detected.")
                continue
            rows.append(row)
    df = pd.DataFrame(rows)
    if df.empty:
        df = pd.DataFrame(columns=STANDARD_CURTAILMENT_COLUMNS)
    df = _normalise_columns(df)
    df.attrs["warnings"] = warnings
    df.attrs["parser_summary"] = {
        "pages_parsed": page_count,
        "rows_extracted": len(df),
        "rows_missing_curtailed_pv_energy_mwh": int(df["curtailed_pv_energy_mwh"].isna().sum()) if "curtailed_pv_energy_mwh" in df.columns else 0,
        "total_estimated_pv_energy_mwh": float(df["estimated_pv_energy_mwh"].fillna(0).sum()) if "estimated_pv_energy_mwh" in df.columns else 0.0,
        "total_curtailed_pv_energy_mwh": float(df["curtailed_pv_energy_mwh"].fillna(0).sum()) if "curtailed_pv_energy_mwh" in df.columns else 0.0,
    }
    return df


def parse_curtailment_file(file_input: Any, filename: str | None = None) -> pd.DataFrame:
    source_name = _resolve_filename(file_input, filename)
    suffix = Path(source_name).suffix.lower()
    if suffix == ".pdf":
        result = parse_curtailment_pdf(file_input, filename=source_name)
    elif suffix == ".csv":
        result = parse_curtailment_csv(file_input)
    elif suffix in {".xlsx", ".xls"}:
        result = parse_curtailment_excel(file_input, filename=source_name)
    else:
        raise ValueError(f"Unsupported curtailment file type: {source_name}")
    result["source_file"] = source_name
    logger.info("Parsed official curtailment file %s with %s rows", source_name, len(result))
    return result.sort_values("date").reset_index(drop=True)
