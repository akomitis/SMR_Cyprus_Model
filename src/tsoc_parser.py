"""Parser for TSOC weekly generation workbooks."""

from __future__ import annotations

import io
import re
import unicodedata
from pathlib import Path
from typing import Iterable

import pandas as pd

from .config import CLEAN_DATASET_PATH, DATA_RAW_DIR, REQUIRED_INPUT_COLUMNS, STANDARD_COLUMNS
from .logging_utils import setup_logger

logger = setup_logger(__name__)


def list_excel_files(folder: Path | str = DATA_RAW_DIR) -> list[Path]:
    """List supported Excel files in a folder."""
    folder_path = Path(folder)
    return sorted([p for p in folder_path.iterdir() if p.suffix.lower() in {".xls", ".xlsx"}]) if folder_path.exists() else []


def _normalise_text(value: object) -> str:
    text = "" if value is None else str(value)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", text.strip().lower())


def read_excel_file(path_or_buffer: Path | str | io.BytesIO) -> dict[str, pd.DataFrame]:
    """Read all sheets from an Excel workbook."""
    engine = None
    if isinstance(path_or_buffer, (str, Path)):
        suffix = Path(path_or_buffer).suffix.lower()
        engine = "xlrd" if suffix == ".xls" else "openpyxl"
    excel_file = pd.ExcelFile(path_or_buffer, engine=engine)
    return {sheet: excel_file.parse(sheet_name=sheet, header=None) for sheet in excel_file.sheet_names}


def detect_header_row(df_raw: pd.DataFrame, max_scan_rows: int = 15) -> int:
    """Detect the header row by searching for timestamp and demand keywords."""
    best_row = 0
    best_score = -1
    for idx in range(min(max_scan_rows, len(df_raw))):
        row_values = [_normalise_text(value) for value in df_raw.iloc[idx].tolist()]
        score = 0
        for target_aliases in STANDARD_COLUMNS.values():
            if any(alias in cell for alias in target_aliases for cell in row_values):
                score += 1
        if score > best_score:
            best_row = idx
            best_score = score
    return best_row


def _select_best_sheet(sheet_map: dict[str, pd.DataFrame]) -> pd.DataFrame:
    best_sheet_name = next(iter(sheet_map))
    best_score = -1
    for sheet_name, sheet_df in sheet_map.items():
        header_row = detect_header_row(sheet_df)
        row_values = [_normalise_text(value) for value in sheet_df.iloc[header_row].tolist()]
        score = sum(
            any(alias in cell for alias in aliases for cell in row_values)
            for aliases in STANDARD_COLUMNS.values()
        )
        if score > best_score:
            best_sheet_name = sheet_name
            best_score = score
    return sheet_map[best_sheet_name]


def standardize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Map source columns to the standard column set."""
    rename_map: dict[str, str] = {}
    for column in df.columns:
        norm_column = _normalise_text(column)
        for standard_name, aliases in STANDARD_COLUMNS.items():
            if any(alias in norm_column for alias in aliases):
                rename_map[column] = standard_name
                break
    df = df.rename(columns=rename_map)
    return df.loc[:, ~df.columns.duplicated()]


def clean_numeric_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Convert numeric columns robustly, including European decimal formatting."""
    for column in df.columns:
        if column == "timestamp":
            continue
        series = df[column].astype(str).str.strip()
        series = series.replace({"": pd.NA, "nan": pd.NA, "None": pd.NA})
        series = series.str.replace(".", "", regex=False).str.replace(",", ".", regex=False)
        parsed = pd.to_numeric(series, errors="coerce")
        if parsed.notna().sum() == 0:
            parsed = pd.to_numeric(df[column], errors="coerce")
        df[column] = parsed
    return df


def parse_timestamp_column(df: pd.DataFrame) -> pd.DataFrame:
    """Parse timestamp column with broad format support."""
    if "timestamp" not in df.columns:
        raise ValueError("Timestamp column could not be identified.")
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce", dayfirst=True)
    df = df.dropna(subset=["timestamp"])
    return df


def parse_tsoc_file(path_or_buffer: Path | str | io.BytesIO, file_name: str | None = None) -> pd.DataFrame:
    """Parse one TSOC workbook into the standard cleaned layout."""
    sheet_map = read_excel_file(path_or_buffer)
    df_raw = _select_best_sheet(sheet_map)
    header_row = detect_header_row(df_raw)
    header = df_raw.iloc[header_row].fillna("").astype(str).tolist()
    df = df_raw.iloc[header_row + 1 :].copy()
    df.columns = header
    df = df.dropna(how="all").reset_index(drop=True)
    df = standardize_columns(df)
    missing = [column for column in REQUIRED_INPUT_COLUMNS if column not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")
    keep_cols = [col for col in STANDARD_COLUMNS if col in df.columns]
    df = df[keep_cols]
    df = clean_numeric_columns(df)
    df = parse_timestamp_column(df)
    df = df.drop_duplicates(subset="timestamp").sort_values("timestamp").reset_index(drop=True)
    df["source_file"] = file_name or (Path(path_or_buffer).name if isinstance(path_or_buffer, (str, Path)) else "uploaded_file")
    logger.info("Parsed %s rows from %s", len(df), df["source_file"].iloc[0] if not df.empty else file_name)
    return df


def parse_many_tsoc_files(paths: Iterable[Path | str | io.BytesIO], uploaded_names: Iterable[str] | None = None) -> pd.DataFrame:
    """Parse and combine multiple TSOC workbooks."""
    parsed_frames: list[pd.DataFrame] = []
    names = list(uploaded_names or [])
    for idx, path in enumerate(paths):
        name = names[idx] if idx < len(names) else None
        try:
            parsed_frames.append(parse_tsoc_file(path, file_name=name))
        except Exception as exc:
            logger.exception("Failed to parse %s", name or path)
            raise ValueError(f"Failed to parse {name or path}: {exc}") from exc
    if not parsed_frames:
        raise ValueError("No Excel files were provided.")
    combined = pd.concat(parsed_frames, ignore_index=True)
    combined = combined.drop_duplicates(subset="timestamp").sort_values("timestamp").reset_index(drop=True)
    return combined


def save_clean_dataset(df: pd.DataFrame, path: Path | str = CLEAN_DATASET_PATH) -> Path:
    """Save cleaned operational dataset to CSV."""
    save_path = Path(path)
    save_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(save_path, index=False)
    logger.info("Saved cleaned dataset to %s", save_path)
    return save_path
