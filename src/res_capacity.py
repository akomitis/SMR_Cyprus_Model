"""Installed RES capacity assumptions and capacity-factor calculations."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from .config import DEFAULT_ASSUMPTIONS_PATH
from .data_validation import detect_time_resolution


@dataclass
class RESCapacityAssumptions:
    installed_pv_distribution_mw: float = 929.0
    installed_wind_distribution_mw: float = 2.4
    installed_biomass_distribution_mw: float = 12.1
    approved_additional_res_distribution_mw: float = 415.5
    total_installed_plus_approved_distribution_mw: float = 1359.0
    installed_wind_transmission_mw: float = 155.1
    source_name: str = "EAC/TSOC RES Hosting Capacity Dashboard"
    source_date: str = "08/10/2025"
    source_note: str = (
        "Dashboard titled 'ΔΥΝΑΜΙΚΟΤΗΤΑ ΥΠΟΔΟΧΗΣ ΑΠΕ-Η – 2025 Οκτώβριος 8'. "
        "Values interpreted from dashboard screenshot."
    )

    @property
    def total_installed_wind_mw(self) -> float:
        return float(self.installed_wind_distribution_mw + self.installed_wind_transmission_mw)

    @property
    def total_known_installed_res_mw(self) -> float:
        return float(
            self.installed_pv_distribution_mw
            + self.installed_wind_distribution_mw
            + self.installed_biomass_distribution_mw
            + self.installed_wind_transmission_mw
        )


def load_res_capacity_assumptions(path: Path | str | None = None) -> RESCapacityAssumptions:
    """Load installed RES capacity assumptions from the default assumptions JSON."""
    assumptions_path = Path(path) if path else DEFAULT_ASSUMPTIONS_PATH
    if not assumptions_path.exists():
        return RESCapacityAssumptions()
    with assumptions_path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    payload = data.get("res_capacity", {})
    return RESCapacityAssumptions(**payload)


def save_res_capacity_assumptions(assumptions: RESCapacityAssumptions, path: Path | str | None = None) -> Path:
    """Persist installed RES capacity assumptions into the default assumptions JSON."""
    assumptions_path = Path(path) if path else DEFAULT_ASSUMPTIONS_PATH
    data: dict[str, Any] = {}
    if assumptions_path.exists():
        with assumptions_path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    data["res_capacity"] = asdict(assumptions)
    assumptions_path.parent.mkdir(parents=True, exist_ok=True)
    assumptions_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return assumptions_path


def capacity_assumptions_to_dataframe(assumptions: RESCapacityAssumptions) -> pd.DataFrame:
    """Convert RES capacity assumptions into a display/export dataframe."""
    rows = asdict(assumptions)
    rows["total_installed_wind_mw"] = assumptions.total_installed_wind_mw
    rows["total_known_installed_res_mw"] = assumptions.total_known_installed_res_mw
    return pd.DataFrame([rows])


def calculate_capacity_factors(
    production_df: pd.DataFrame,
    res_capacity: RESCapacityAssumptions,
    curtailment_summary: dict | None = None,
    dt_hours: float | None = None,
) -> dict[str, Any]:
    """Calculate accepted and estimated-available RES capacity factors."""
    if production_df is None or production_df.empty:
        return {
            "installed_pv_capacity_mw": res_capacity.installed_pv_distribution_mw,
            "installed_wind_capacity_mw": res_capacity.total_installed_wind_mw,
            "installed_biomass_capacity_mw": res_capacity.installed_biomass_distribution_mw,
            "approved_additional_res_mw": res_capacity.approved_additional_res_distribution_mw,
            "total_known_installed_res_mw": res_capacity.total_known_installed_res_mw,
            "accepted_pv_generation_mwh": 0.0,
            "accepted_wind_generation_mwh": 0.0,
            "accepted_res_generation_mwh": 0.0,
            "accepted_pv_capacity_factor_percent": float("nan"),
            "accepted_wind_capacity_factor_percent": float("nan"),
            "official_curtailed_res_pv_mwh": float("nan"),
            "estimated_available_pv_generation_mwh": float("nan"),
            "estimated_available_pv_capacity_factor_percent": float("nan"),
            "official_res_pv_curtailment_rate_percent": float("nan"),
            "source_name": res_capacity.source_name,
            "source_date": res_capacity.source_date,
            "notes": "No production dataset is loaded, so capacity factors cannot yet be calculated.",
        }

    working = production_df.copy()
    if dt_hours is None:
        dt_hours = detect_time_resolution(working).dt_hours
    actual_dt_hours = (
        working["timestamp"].sort_values().diff().dt.total_seconds().div(3600).fillna(dt_hours)
        if "timestamp" in working.columns
        else pd.Series(dt_hours, index=working.index)
    )
    accepted_pv_generation_mwh = float((working.get("pv_mw", 0).fillna(0) * actual_dt_hours).sum())
    accepted_wind_generation_mwh = float((working.get("wind_mw", 0).fillna(0) * actual_dt_hours).sum())
    accepted_res_generation_mwh = accepted_pv_generation_mwh + accepted_wind_generation_mwh

    accepted_pv_cf = (
        accepted_pv_generation_mwh / (res_capacity.installed_pv_distribution_mw * 8760) * 100
        if res_capacity.installed_pv_distribution_mw > 0
        else float("nan")
    )
    accepted_wind_cf = (
        accepted_wind_generation_mwh / (res_capacity.total_installed_wind_mw * 8760) * 100
        if res_capacity.total_installed_wind_mw > 0
        else float("nan")
    )

    official_curtailed = float("nan")
    estimated_available = float("nan")
    available_pv_cf = float("nan")
    official_rate = float("nan")
    notes = (
        "Installed capacity assumptions are used for capacity-factor and plausibility checks. "
        "They are not used directly to calculate curtailment."
    )

    if curtailment_summary:
        official_curtailed = float(
            curtailment_summary.get(
                "official_curtailed_res_pv_mwh",
                curtailment_summary.get("total_curtailed_pv_energy_mwh", float("nan")),
            )
        )
        estimated_available = accepted_pv_generation_mwh + official_curtailed
        available_pv_cf = (
            estimated_available / (res_capacity.installed_pv_distribution_mw * 8760) * 100
            if res_capacity.installed_pv_distribution_mw > 0
            else float("nan")
        )
        official_rate = 100 * official_curtailed / estimated_available if estimated_available else float("nan")
    else:
        notes += " Official curtailment data are not loaded, so available PV metrics remain blank."

    return {
        "installed_pv_capacity_mw": res_capacity.installed_pv_distribution_mw,
        "installed_wind_capacity_mw": res_capacity.total_installed_wind_mw,
        "installed_biomass_capacity_mw": res_capacity.installed_biomass_distribution_mw,
        "approved_additional_res_mw": res_capacity.approved_additional_res_distribution_mw,
        "total_known_installed_res_mw": res_capacity.total_known_installed_res_mw,
        "accepted_pv_generation_mwh": accepted_pv_generation_mwh,
        "accepted_wind_generation_mwh": accepted_wind_generation_mwh,
        "accepted_res_generation_mwh": accepted_res_generation_mwh,
        "accepted_pv_capacity_factor_percent": accepted_pv_cf,
        "accepted_wind_capacity_factor_percent": accepted_wind_cf,
        "official_curtailed_res_pv_mwh": official_curtailed,
        "estimated_available_pv_generation_mwh": estimated_available,
        "estimated_available_pv_capacity_factor_percent": available_pv_cf,
        "official_res_pv_curtailment_rate_percent": official_rate,
        "source_name": res_capacity.source_name,
        "source_date": res_capacity.source_date,
        "notes": notes,
    }
