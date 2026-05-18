"""Fossil fuel, merit-order dispatch, and CO2 calculations."""

from __future__ import annotations

import numpy as np
import pandas as pd


def calculate_fuel_mass(fuel_energy_mwh: float | pd.Series, lhv_mj_per_kg: float | str | None) -> float | pd.Series | None:
    """Convert fuel energy in MWh_fuel to tonnes of fuel when LHV exists."""
    if lhv_mj_per_kg in (None, "", "NA") or pd.isna(lhv_mj_per_kg):
        return None
    fuel_energy_mj = fuel_energy_mwh * 3600
    fuel_mass_kg = fuel_energy_mj / float(lhv_mj_per_kg)
    return fuel_mass_kg / 1000


def calculate_average_fossil(
    fossil_mw_series: pd.Series,
    dt_hours: float,
    efficiency: float,
    ef: float,
    lhv_mj_per_kg: float | str | None = None,
) -> pd.DataFrame:
    """Calculate average fossil equivalent fuel use, mass, and emissions."""
    fossil_electric_mwh = fossil_mw_series.fillna(0) * dt_hours
    fuel_energy_mwh = fossil_electric_mwh / efficiency
    co2_kg = fuel_energy_mwh * ef
    co2_tonnes = co2_kg / 1000
    fuel_mass_tonnes = calculate_fuel_mass(fuel_energy_mwh, lhv_mj_per_kg)
    return pd.DataFrame(
        {
            "fossil_electric_mwh": fossil_electric_mwh,
            "fuel_energy_mwh": fuel_energy_mwh,
            "fuel_mass_tonnes": fuel_mass_tonnes if fuel_mass_tonnes is not None else np.nan,
            "co2_tonnes": co2_tonnes,
        },
        index=fossil_mw_series.index,
    )


def _dispatch_capacity(tech: pd.Series) -> float:
    return float(tech.get("available_capacity_mw", tech.get("capacity_mw", 0)) or 0)


def allocate_fossil_by_merit_order(
    fossil_mw_series: pd.Series,
    tech_table: pd.DataFrame,
    dt_hours: float,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Dispatch fossil demand by editable merit order with optional station detail."""
    technologies = tech_table.copy().sort_values("dispatch_order").reset_index(drop=True)
    if "lhv_mj_per_kg" in technologies.columns:
        technologies["lhv_mj_per_kg"] = technologies["lhv_mj_per_kg"].replace("", np.nan)
    per_timestep_records: list[dict[str, float | pd.Timestamp]] = []
    tech_summary_records: list[dict[str, float | str]] = []
    station_summary_records: list[dict[str, float | str]] = []
    total_capacity = float(technologies.apply(_dispatch_capacity, axis=1).sum())

    for timestamp, required_mw in fossil_mw_series.fillna(0).items():
        remaining = max(float(required_mw), 0.0)
        row: dict[str, float | pd.Timestamp] = {"timestamp": timestamp, "unmet_load_mw": max(0.0, remaining - total_capacity)}
        for _, tech in technologies.iterrows():
            tech_name = str(tech.get("technology", "Unknown"))
            station_name = str(tech.get("station", "Unspecified"))
            dispatch_mw = min(remaining, _dispatch_capacity(tech))
            remaining -= dispatch_mw
            electric_mwh = dispatch_mw * dt_hours
            fuel_energy_mwh = electric_mwh / float(tech["efficiency"]) if dispatch_mw > 0 else 0.0
            fuel_mass_tonnes = calculate_fuel_mass(fuel_energy_mwh, tech.get("lhv_mj_per_kg"))
            co2_tonnes = fuel_energy_mwh * float(tech["emission_factor_kgco2_per_mwh_fuel"]) / 1000
            fuel_type = str(tech.get("fuel_type", "unknown"))

            row[f"{tech_name}_mw"] = dispatch_mw
            row[f"{tech_name}_electric_mwh"] = electric_mwh
            row[f"{tech_name}_fuel_mwh"] = fuel_energy_mwh
            row[f"{tech_name}_fuel_tonnes"] = fuel_mass_tonnes if fuel_mass_tonnes is not None else np.nan
            row[f"{tech_name}_co2_tonnes"] = co2_tonnes

            tech_summary_records.append(
                {
                    "station": station_name,
                    "technology": tech_name,
                    "fuel_type": fuel_type,
                    "dispatch_mwh": electric_mwh,
                    "fuel_energy_mwh": fuel_energy_mwh,
                    "fuel_mass_tonnes": fuel_mass_tonnes if fuel_mass_tonnes is not None else np.nan,
                    "co2_tonnes": co2_tonnes,
                }
            )
            station_summary_records.append(
                {
                    "station": station_name,
                    "dispatch_mwh": electric_mwh,
                    "fuel_energy_mwh": fuel_energy_mwh,
                    "fuel_mass_tonnes": fuel_mass_tonnes if fuel_mass_tonnes is not None else np.nan,
                    "co2_tonnes": co2_tonnes,
                }
            )
        per_timestep_records.append(row)

    dispatch_df = pd.DataFrame(per_timestep_records).set_index("timestamp")
    tech_summary_df = pd.DataFrame(tech_summary_records).groupby(["station", "technology", "fuel_type"], dropna=False).sum(numeric_only=True).reset_index()
    station_summary_df = pd.DataFrame(station_summary_records).groupby("station", dropna=False).sum(numeric_only=True).reset_index()
    return dispatch_df, tech_summary_df, station_summary_df
