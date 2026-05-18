"""Secondary parser for TSOC export validation files."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import pandas as pd

from .config import RES_EXPORT_ALIASES, RPRODUCTION_ALIASES, SECONDARY_EXPORT_MERGED_PATH, normalize_text
from .logging_utils import setup_logger

logger = setup_logger(__name__)


def detect_export_file_type(file_name: str) -> str:
    """Detect supported secondary TSOC export file type."""
    normalized = normalize_text(file_name)
    if "export respenetrationrates" in normalized or "export_respenetrationrates" in normalized:
        return "res_penetration"
    if "export rproduction" in normalized or "export_rproduction" in normalized:
        return "renewable_production"
    return "unknown"


def read_export_workbook(path_or_buffer: Path | str | io.BytesIO) -> tuple[str, pd.DataFrame]:
    """Read the first useful sheet from a TSOC export workbook."""
    engine = None
    if isinstance(path_or_buffer, (str, Path)):
        engine = "xlrd" if Path(path_or_buffer).suffix.lower() == ".xls" else "openpyxl"
    excel = pd.ExcelFile(path_or_buffer, engine=engine)
    best_sheet = excel.sheet_names[0]
    best_rows = -1
    best_df = pd.DataFrame()
    for sheet in excel.sheet_names:
        df = excel.parse(sheet_name=sheet)
        non_empty = int(df.dropna(how="all").shape[0])
        if non_empty > best_rows:
            best_rows = non_empty
            best_sheet = sheet
            best_df = df
    return best_sheet, best_df


def _match_columns(df: pd.DataFrame, aliases: dict[str, list[str]]) -> pd.DataFrame:
    rename_map: dict[str, str] = {}
    for column in df.columns:
        norm_col = normalize_text(column)
        for target, target_aliases in aliases.items():
            if any(alias in norm_col for alias in target_aliases):
                rename_map[column] = target
                break
    result = df.rename(columns=rename_map)
    keep = [col for col in ["timestamp", "load_mw", "conventional_mw", "pv_mw", "wind_mw"] if col in result.columns]
    return result[keep]


def _convert_numeric(series: pd.Series) -> pd.Series:
    text = series.astype(str).str.strip()
    direct = pd.to_numeric(text, errors="coerce")
    comma_decimal = pd.to_numeric(text.str.replace(",", ".", regex=False), errors="coerce")
    european = pd.to_numeric(text.str.replace(".", "", regex=False).str.replace(",", ".", regex=False), errors="coerce")
    return direct.where(direct.notna(), comma_decimal.where(comma_decimal.notna(), european))


def parse_secondary_export_file(path_or_buffer: Path | str | io.BytesIO, file_name: str | None = None) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Parse a supported secondary TSOC export workbook."""
    source_name = file_name or (Path(path_or_buffer).name if isinstance(path_or_buffer, (str, Path)) else "uploaded_secondary.xlsx")
    file_type = detect_export_file_type(source_name)
    if file_type == "unknown":
        raise ValueError(f"Unsupported secondary export file type for {source_name}")
    sheet_name, df = read_export_workbook(path_or_buffer)
    aliases = RES_EXPORT_ALIASES if file_type == "res_penetration" else RPRODUCTION_ALIASES
    result = _match_columns(df, aliases)
    if "timestamp" not in result.columns:
        raise ValueError(f"Timestamp column could not be identified in {source_name}")
    result["timestamp"] = pd.to_datetime(result["timestamp"], errors="coerce", dayfirst=True)
    for column in [col for col in result.columns if col != "timestamp"]:
        result[column] = _convert_numeric(result[column])
    result = result.dropna(how="all").dropna(subset=["timestamp"]).drop_duplicates(subset="timestamp").sort_values("timestamp").reset_index(drop=True)
    result["source_file"] = source_name
    metadata = {"file_type": file_type, "sheet_name": sheet_name, "source_file": source_name}
    logger.info("Parsed secondary export %s with %s rows", source_name, len(result))
    return result, metadata


def merge_secondary_exports(frames: list[pd.DataFrame]) -> pd.DataFrame:
    """Merge secondary export datasets on timestamp for cross-checking."""
    if not frames:
        return pd.DataFrame()
    merged = frames[0].copy()
    for frame in frames[1:]:
        frame_no_source = frame.drop(columns=[col for col in ["source_file"] if col in frame.columns])
        merged = merged.merge(frame_no_source, on="timestamp", how="outer", suffixes=("", "_dup"))
        for column in list(merged.columns):
            if column.endswith("_dup"):
                base = column[:-4]
                if base in merged.columns:
                    merged[base] = merged[base].combine_first(merged[column])
                else:
                    merged = merged.rename(columns={column: base})
                if column in merged.columns:
                    merged = merged.drop(columns=[column])
    merged = merged.sort_values("timestamp").reset_index(drop=True)
    return merged


def save_secondary_export_dataset(df: pd.DataFrame, path: Path | str = SECONDARY_EXPORT_MERGED_PATH) -> Path:
    """Save merged secondary export data."""
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False)
    return output_path


def parse_curtailment_file(path_or_buffer: Path | str | io.BytesIO, filename: str | None = None) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Parse optional curtailment report files with flexible column detection."""
    source_name = filename or (Path(path_or_buffer).name if isinstance(path_or_buffer, (str, Path)) else "uploaded_curtailment.xlsx")
    sheet_name, df = read_export_workbook(path_or_buffer)
    rename_map: dict[str, str] = {}
    for column in df.columns:
        norm = normalize_text(column)
        if "timestamp" in norm or "ημερομην" in norm or "ωρα" in norm:
            rename_map[column] = "timestamp"
        elif "pv" in norm and "curtail" in norm:
            rename_map[column] = "pv_curtailment_mw"
        elif "wind" in norm and "curtail" in norm:
            rename_map[column] = "wind_curtailment_mw"
        elif "total" in norm and "curtail" in norm:
            rename_map[column] = "total_curtailment_mw"
        elif "curtail" in norm and "mwh" in norm:
            rename_map[column] = "total_curtailment_mwh"
    result = df.rename(columns=rename_map)
    keep = [col for col in ["timestamp", "pv_curtailment_mw", "wind_curtailment_mw", "total_curtailment_mw", "total_curtailment_mwh"] if col in result.columns]
    result = result[keep]
    if "timestamp" not in result.columns:
        raise ValueError("Curtailment file timestamp column could not be identified.")
    result["timestamp"] = pd.to_datetime(result["timestamp"], errors="coerce", dayfirst=True)
    for column in [col for col in result.columns if col != "timestamp"]:
        result[column] = _convert_numeric(result[column])
    result = result.dropna(subset=["timestamp"]).sort_values("timestamp").drop_duplicates(subset="timestamp").reset_index(drop=True)
    if "total_curtailment_mw" not in result.columns and {"pv_curtailment_mw", "wind_curtailment_mw"}.issubset(result.columns):
        result["total_curtailment_mw"] = result["pv_curtailment_mw"].fillna(0) + result["wind_curtailment_mw"].fillna(0)
    return result, {"file_type": "curtailment", "sheet_name": sheet_name, "source_file": source_name, "detected_columns": keep}
