"""Configuration helpers and project constants for CySMR-Flex."""

from __future__ import annotations

import json
import unicodedata
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BASE_DIR
DATA_RAW_DIR = BASE_DIR / "data_raw"
DATA_PROCESSED_DIR = BASE_DIR / "data_processed"
ASSUMPTIONS_DIR = BASE_DIR / "assumptions"
OUTPUTS_DIR = BASE_DIR / "outputs"
FIGURES_DIR = OUTPUTS_DIR / "figures"
TABLES_DIR = OUTPUTS_DIR / "tables"
SCENARIOS_DIR = OUTPUTS_DIR / "scenarios"
REPORTS_DIR = OUTPUTS_DIR / "reports"
DEFAULT_ASSUMPTIONS_PATH = ASSUMPTIONS_DIR / "default_assumptions.json"
FOSSIL_ASSUMPTIONS_PATH = ASSUMPTIONS_DIR / "fossil_fuel_assumptions.csv"
MODEL_LOG_PATH = OUTPUTS_DIR / "model.log"

PRIMARY_CLEAN_DATASET_PATH = DATA_PROCESSED_DIR / "cyprus_operational_2025_clean.csv"
SECONDARY_EXPORT_MERGED_PATH = DATA_PROCESSED_DIR / "cyprus_secondary_exports_clean.csv"
DEFAULT_REPORT_PATH = REPORTS_DIR / "cysmr_flex_results_report.md"
EXPECTED_2025_ROWS_15MIN = 35040

ANNUAL_FILE_KEYWORDS = ["ημερήσια παραγωγή", "imerisia paragwgi", "2025"]
RES_EXPORT_KEYWORDS = ["export_respenetrationrates"]
RPRODUCTION_KEYWORDS = ["export_rproduction"]

ANNUAL_COLUMN_ALIASES = {
    "timestamp": [
        "timestamp",
        "timestamp start",
        "start",
        "start time",
        "from",
        "από",
        "ημερομηνία",
        "ωρα εναρξης",
        "ώρα έναρξης",
        "period start",
    ],
    "timestamp_end": [
        "timestamp end",
        "end",
        "end time",
        "to",
        "έως",
        "μεχρι",
        "μέχρι",
        "ωρα ληξης",
        "ώρα λήξης",
        "period end",
    ],
    "wind_mw": [
        "αιολ",
        "wind",
    ],
    "load_mw": [
        "συνολικ",
        "συνολική παραγωγή",
        "total system generation",
        "system generation",
        "generation",
        "load",
        "demand",
    ],
    "pv_mw": [
        "φβ",
        "pv",
        "solar",
        "distributed pv",
        "διεσπαρ",
        "βιομαζ",
    ],
    "conventional_mw": [
        "συμβατικ",
        "conventional",
    ],
}

RES_EXPORT_ALIASES = {
    "timestamp": ["timestamp", "ημερομηνία", "ώρα"],
    "load_mw": ["συνολική ζήτηση", "συνολικη ζητηση", "load", "demand"],
    "conventional_mw": ["συμβατική παραγωγή", "συμβατικη παραγωγη", "conventional"],
    "pv_mw": [
        "εκτίμηση διεσπαρμένης παραγωγής από φβ και βιομάζα",
        "εκτιμηση διεσπαρμενης παραγωγης απο φβ και βιομαζα",
        "φβ/βιομάζας",
        "distributed",
        "pv",
    ],
    "wind_mw": ["αιολική παραγωγή", "αιολικη παραγωγη", "wind"],
}

RPRODUCTION_ALIASES = {
    "timestamp": ["timestamp", "ημερομηνία", "ώρα"],
    "pv_mw": ["εκτίμηση διεσπαρμένης παραγωγής", "εκτιμηση διεσπαρμενης παραγωγης", "pv"],
    "wind_mw": ["αιολική παραγωγή", "αιολικη παραγωγη", "wind"],
}


def normalize_text(value: object) -> str:
    """Normalize Greek or English header text for fuzzy matching."""
    text = "" if value is None else str(value).strip().lower()
    text = unicodedata.normalize("NFKD", text)
    text = "".join(char for char in text if not unicodedata.combining(char))
    return " ".join(text.replace("\n", " ").replace("_", " ").split())


def ensure_directories() -> None:
    """Create the expected project directories."""
    for path in [
        DATA_RAW_DIR,
        DATA_PROCESSED_DIR,
        ASSUMPTIONS_DIR,
        OUTPUTS_DIR,
        FIGURES_DIR,
        TABLES_DIR,
        SCENARIOS_DIR,
        REPORTS_DIR,
    ]:
        path.mkdir(parents=True, exist_ok=True)


def ensure_project_directories() -> None:
    """Backward-friendly alias for app startup directory creation."""
    ensure_directories()


def load_default_assumptions() -> dict[str, Any]:
    """Load assumptions from JSON."""
    with DEFAULT_ASSUMPTIONS_PATH.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def detect_primary_annual_file(folder: Path | str = DATA_RAW_DIR) -> Path | None:
    """Find the annual 2025 workbook when present."""
    folder_path = Path(folder)
    if not folder_path.exists():
        return None
    candidates = [
        path
        for path in folder_path.iterdir()
        if path.is_file() and path.suffix.lower() in {".xls", ".xlsx"}
    ]
    ranked: list[tuple[int, Path]] = []
    for path in candidates:
        normalized = normalize_text(path.name)
        score = sum(keyword in normalized for keyword in ANNUAL_FILE_KEYWORDS)
        if score:
            ranked.append((score, path))
    if not ranked:
        return None
    ranked.sort(key=lambda item: (-item[0], item[1].name))
    return ranked[0][1]
