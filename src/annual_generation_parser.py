"""Primary parser for the annual Cyprus 2025 system generation workbook."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import pandas as pd

from .config import (
    ANNUAL_COLUMN_ALIASES,
    DATA_RAW_DIR,
    PRIMARY_CLEAN_DATASET_PATH,
    detect_primary_annual_file,
    normalize_text,
)
from .logging_utils import setup_logger

logger = setup_logger(__name__)


def list_annual_candidates(folder: Path | str = DATA_RAW_DIR) -> list[Path]:
    """List candidate annual workbooks."""
    folder_path = Path(folder)
    if not folder_path.exists():
        return []
    return sorted([path for path in folder_path.iterdir() if path.suffix.lower() in {".xls", ".xlsx"}])


def _reset_if_seekable(file_input: Any) -> Any:
    """Reset uploaded or in-memory file objects before pandas reads them."""
    if hasattr(file_input, "seek"):
        file_input.seek(0)
    return file_input


def _resolve_source_name(file_input: Any, filename: str | None = None) -> str:
    """Resolve a readable source filename for metadata and UI display."""
    if filename:
        return filename
    if isinstance(file_input, (str, Path)):
        return Path(file_input).name
    if hasattr(file_input, "name"):
        return Path(str(file_input.name)).name
    return "uploaded_annual_file.xlsx"


def read_excel_sheets(file_input: Any) -> dict[str, pd.DataFrame]:
    """Read all sheets without assuming header row placement."""
    engine = None
    if isinstance(file_input, (str, Path)):
        engine = "xlrd" if Path(file_input).suffix.lower() == ".xls" else "openpyxl"
    excel = pd.ExcelFile(_reset_if_seekable(file_input), engine=engine)
    return {sheet: excel.parse(sheet_name=sheet, header=None) for sheet in excel.sheet_names}


def detect_sheet(sheet_map: dict[str, pd.DataFrame]) -> tuple[str, pd.DataFrame]:
    """Select the sheet that most resembles the annual data table."""
    ranked: list[tuple[int, str]] = []
    for sheet_name, df in sheet_map.items():
        score = 0
        norm_sheet = normalize_text(sheet_name)
        if "2025" in norm_sheet:
            score += 2
        for row_idx in range(min(15, len(df))):
            row_values = [normalize_text(value) for value in df.iloc[row_idx].tolist()]
            row_text = " | ".join(row_values)
            if any(alias in row_text for aliases in ANNUAL_COLUMN_ALIASES.values() for alias in aliases):
                score += 1
        ranked.append((score, sheet_name))
    ranked.sort(key=lambda item: (-item[0], item[1]))
    best_sheet = ranked[0][1]
    return best_sheet, sheet_map[best_sheet]


def detect_header_row(df_raw: pd.DataFrame, max_scan_rows: int = 20) -> int:
    """Detect the most likely header row."""
    best_row = 0
    best_score = -1
    for idx in range(min(max_scan_rows, len(df_raw))):
        row_values = [normalize_text(value) for value in df_raw.iloc[idx].tolist()]
        score = 0
        for aliases in ANNUAL_COLUMN_ALIASES.values():
            if any(alias in cell for alias in aliases for cell in row_values):
                score += 1
        if score > best_score:
            best_row = idx
            best_score = score
    return best_row


def convert_numeric_series(series: pd.Series) -> pd.Series:
    """Convert mixed-format numeric text to float."""
    text = series.astype(str).str.strip()
    text = text.replace({"": pd.NA, "nan": pd.NA, "None": pd.NA})
    direct = pd.to_numeric(text, errors="coerce")
    european = pd.to_numeric(text.str.replace(".", "", regex=False).str.replace(",", ".", regex=False), errors="coerce")
    comma_decimal = pd.to_numeric(text.str.replace(",", ".", regex=False), errors="coerce")
    return direct.where(direct.notna(), comma_decimal.where(comma_decimal.notna(), european))


def detect_date_columns(df: pd.DataFrame) -> list[str]:
    """Identify date-like columns from a prepared table."""
    date_cols: list[str] = []
    for column in df.columns:
        if pd.api.types.is_datetime64_any_dtype(df[column]):
            date_cols.append(column)
            continue
        if pd.api.types.is_numeric_dtype(df[column]):
            continue
        sample = df[column].dropna().astype(str).head(10)
        date_like = sample.str.contains(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}:\d{2}", regex=True).sum()
        if date_like == 0:
            continue
        parsed = pd.to_datetime(df[column], errors="coerce", dayfirst=True)
        if parsed.notna().sum() >= max(5, int(len(df) * 0.5)):
            date_cols.append(column)
    return date_cols


def _alias_match(column: str, target: str) -> bool:
    norm_col = normalize_text(column)
    return any(alias in norm_col for alias in ANNUAL_COLUMN_ALIASES[target])


def _fallback_select_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Fallback parser based on expected column positions A, C, E, G, I, K."""
    columns = list(df.columns)
    position_map = {
        "timestamp": 0,
        "timestamp_end": 2,
        "wind_mw": 4,
        "load_mw": 6,
        "pv_mw": 8,
        "conventional_mw": 10,
    }
    selected = {}
    for target, idx in position_map.items():
        if idx < len(columns):
            selected[target] = df.iloc[:, idx]
    return pd.DataFrame(selected)


def standardize_annual_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Map annual workbook columns to the standard model schema."""
    renamed: dict[str, str] = {}
    for column in df.columns:
        for target in ANNUAL_COLUMN_ALIASES:
            if _alias_match(str(column), target):
                renamed[column] = target
                break
    standardized = df.rename(columns=renamed)
    standardized = standardized.loc[:, ~standardized.columns.duplicated()]
    date_columns = detect_date_columns(standardized)
    if "timestamp" not in standardized.columns and date_columns:
        standardized = standardized.rename(columns={date_columns[0]: "timestamp"})
    if "timestamp_end" not in standardized.columns and len(date_columns) > 1:
        standardized = standardized.rename(columns={date_columns[1]: "timestamp_end"})
    if "timestamp" not in standardized.columns:
        standardized = _fallback_select_columns(df)
    for column in ["wind_mw", "load_mw", "pv_mw", "conventional_mw"]:
        if column not in standardized.columns:
            standardized = _fallback_select_columns(df)
            break
    keep = [col for col in ["timestamp", "timestamp_end", "load_mw", "pv_mw", "wind_mw", "conventional_mw"] if col in standardized.columns]
    return standardized[keep]


def clean_annual_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Clean the standardized annual dataframe."""
    result = df.dropna(how="all").copy()
    result["timestamp"] = pd.to_datetime(result["timestamp"], errors="coerce", dayfirst=True)
    if "timestamp_end" in result.columns:
        result["timestamp_end"] = pd.to_datetime(result["timestamp_end"], errors="coerce", dayfirst=True)
    for column in ["load_mw", "pv_mw", "wind_mw", "conventional_mw"]:
        if column in result.columns:
            result[column] = convert_numeric_series(result[column])
    result = result.dropna(subset=["timestamp"])
    result = result.drop_duplicates(subset="timestamp").sort_values("timestamp").reset_index(drop=True)
    return result


def parse_annual_generation_file(file_input: Any, filename: str | None = None) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Parse the annual 2025 Cyprus workbook."""
    source_name = _resolve_source_name(file_input, filename)
    sheet_map = read_excel_sheets(file_input)
    sheet_name, raw_sheet = detect_sheet(sheet_map)
    header_row = detect_header_row(raw_sheet)
    header = raw_sheet.iloc[header_row].fillna("").astype(str).tolist()
    table = raw_sheet.iloc[header_row + 1 :].copy()
    table.columns = header
    if table.dropna(how="all").empty:
        table = raw_sheet.copy()
        table.columns = [f"col_{idx}" for idx in range(len(table.columns))]
    standardized = standardize_annual_columns(table)
    cleaned = clean_annual_dataframe(standardized)
    metadata = {
        "file_type": "annual_generation_2025",
        "sheet_name": sheet_name,
        "source_file": source_name,
        "header_row": header_row,
    }
    cleaned["source_file"] = metadata["source_file"]
    logger.info("Parsed annual file %s with %s rows from sheet %s", metadata["source_file"], len(cleaned), sheet_name)
    return cleaned, metadata


def parse_primary_annual_file_from_raw() -> tuple[pd.DataFrame, dict[str, Any]]:
    """Locate and parse the primary annual file from data_raw."""
    annual_file = detect_primary_annual_file(DATA_RAW_DIR)
    if annual_file is None:
        raise FileNotFoundError("No annual 2025 generation workbook was detected in data_raw.")
    return parse_annual_generation_file(annual_file)


def save_clean_annual_dataset(df: pd.DataFrame, path: Path | str = PRIMARY_CLEAN_DATASET_PATH) -> Path:
    """Save cleaned annual dataset to CSV."""
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False)
    return output_path
