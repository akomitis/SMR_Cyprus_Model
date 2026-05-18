"""Analysis helpers for official RES/PV curtailment evidence."""

from __future__ import annotations

import pandas as pd

from .baseline_analysis import add_energy_columns
from .res_capacity import RESCapacityAssumptions, calculate_capacity_factors


def calculate_curtailment_summary(curtailment_df: pd.DataFrame) -> dict:
    if curtailment_df is None or curtailment_df.empty:
        return {}
    df = curtailment_df.copy()
    total_estimated = float(df["estimated_pv_energy_mwh"].fillna(0).sum())
    total_curtailed = float(df["curtailed_pv_energy_mwh"].fillna(0).sum())
    weighted_rate = 100 * total_curtailed / total_estimated if total_estimated else 0.0
    max_series = df["curtailed_pv_energy_mwh"].fillna(0)
    max_row = df.loc[max_series.idxmax()] if not max_series.empty else pd.Series(dtype=object)
    return {
        "report_days": int(df["date"].dropna().nunique()),
        "first_date": df["date"].min(),
        "last_date": df["date"].max(),
        "total_estimated_pv_energy_mwh": total_estimated,
        "total_curtailed_pv_energy_mwh": total_curtailed,
        "official_curtailed_res_pv_mwh": total_curtailed,
        "weighted_curtailment_rate_percent": weighted_rate,
        "average_daily_curtailed_mwh": float(df["curtailed_pv_energy_mwh"].fillna(0).mean()),
        "max_daily_curtailed_mwh": float(max_series.max()),
        "max_daily_curtailment_date": max_row.get("date"),
        "max_daily_curtailment_percent": float(df["curtailment_percentage"].fillna(0).max()),
        "days_above_50_percent": int((df["curtailment_percentage"].fillna(0) > 50).sum()),
        "days_above_70_percent": int((df["curtailment_percentage"].fillna(0) > 70).sum()),
    }


def monthly_curtailment_summary(curtailment_df: pd.DataFrame) -> pd.DataFrame:
    if curtailment_df is None or curtailment_df.empty:
        return pd.DataFrame()
    df = curtailment_df.copy()
    df["month"] = pd.to_datetime(df["date"]).dt.to_period("M").astype(str)
    grouped = df.groupby("month", dropna=False)
    result = grouped.agg(
        report_days=("date", "count"),
        estimated_pv_energy_mwh=("estimated_pv_energy_mwh", "sum"),
        curtailed_pv_energy_mwh=("curtailed_pv_energy_mwh", "sum"),
        average_daily_curtailed_mwh=("curtailed_pv_energy_mwh", "mean"),
        max_daily_curtailed_mwh=("curtailed_pv_energy_mwh", "max"),
    ).reset_index()
    result["official_curtailed_res_pv_mwh"] = result["curtailed_pv_energy_mwh"]
    result["weighted_curtailment_rate_percent"] = (
        100 * result["curtailed_pv_energy_mwh"] / result["estimated_pv_energy_mwh"].replace(0, pd.NA)
    ).fillna(0.0)
    return result


def calculate_official_res_pv_curtailment_from_generation(
    production_df: pd.DataFrame,
    curtailment_df: pd.DataFrame,
    res_capacity_assumptions: RESCapacityAssumptions,
) -> dict:
    """Combine accepted PV generation with official curtailed RES/PV energy."""
    curtailment_summary = calculate_curtailment_summary(curtailment_df)
    capacity_metrics = calculate_capacity_factors(
        production_df,
        res_capacity_assumptions,
        curtailment_summary=curtailment_summary,
    )
    return {
        "accepted_pv_generation_mwh": capacity_metrics["accepted_pv_generation_mwh"],
        "official_curtailed_res_pv_mwh": capacity_metrics["official_curtailed_res_pv_mwh"],
        "estimated_available_pv_generation_mwh": capacity_metrics["estimated_available_pv_generation_mwh"],
        "official_res_pv_curtailment_rate_percent": capacity_metrics["official_res_pv_curtailment_rate_percent"],
        "accepted_pv_capacity_factor_percent": capacity_metrics["accepted_pv_capacity_factor_percent"],
        "available_pv_capacity_factor_percent": capacity_metrics["estimated_available_pv_capacity_factor_percent"],
    }


def combine_production_and_curtailment(production_df: pd.DataFrame, curtailment_df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    if production_df is None or production_df.empty or curtailment_df is None or curtailment_df.empty:
        return pd.DataFrame(), {}
    production = add_energy_columns(production_df)
    actual_pv_generation_mwh = float(production["pv_mwh"].fillna(0).sum()) if "pv_mwh" in production.columns else 0.0
    official_curtailed_res_pv_mwh = float(curtailment_df["curtailed_pv_energy_mwh"].fillna(0).sum())
    official_available_pv_mwh = actual_pv_generation_mwh + official_curtailed_res_pv_mwh
    annual_rate = 100 * official_curtailed_res_pv_mwh / official_available_pv_mwh if official_available_pv_mwh else 0.0
    summary = {
        "actual_pv_generation_mwh": actual_pv_generation_mwh,
        "official_curtailed_pv_mwh": official_curtailed_res_pv_mwh,
        "official_curtailed_res_pv_mwh": official_curtailed_res_pv_mwh,
        "official_available_pv_mwh": official_available_pv_mwh,
        "annual_official_curtailment_rate_percent": annual_rate,
        "note": "The official annual curtailment rate is calculated as curtailed RES/PV energy divided by actual accepted PV generation plus curtailed RES/PV energy.",
    }
    return pd.DataFrame([summary]), summary


def compare_simulated_vs_official_curtailment(scenario_summary: pd.DataFrame, official_summary: dict) -> pd.DataFrame:
    if scenario_summary is None or scenario_summary.empty or not official_summary:
        return pd.DataFrame()
    official_curtailed = float(
        official_summary.get(
            "official_curtailed_res_pv_mwh",
            official_summary.get("official_curtailed_pv_mwh", official_summary.get("total_curtailed_pv_energy_mwh", 0.0)),
        )
    )
    scenario_name_col = "scenario_name" if "scenario_name" in scenario_summary.columns else "scenario"
    result = scenario_summary[[scenario_name_col, "total_curtailment_mwh"]].copy()
    result["official_curtailed_res_pv_mwh"] = official_curtailed
    result["difference_mwh"] = result["total_curtailment_mwh"] - official_curtailed
    result["difference_percent"] = 100 * result["difference_mwh"] / official_curtailed if official_curtailed else 0.0
    result["comment"] = result["difference_mwh"].apply(
        lambda value: "Scenario curtailment is lower than the official 2025 RES/PV curtailment scale."
        if value < 0
        else "Scenario curtailment is higher than the official 2025 RES/PV curtailment scale."
    )
    return result.rename(
        columns={
            scenario_name_col: "scenario",
            "total_curtailment_mwh": "simulated_curtailment_mwh",
        }
    )


def reconstruct_available_res_timeseries(
    production_df: pd.DataFrame,
    curtailment_df: pd.DataFrame | None,
) -> tuple[pd.DataFrame, list[str]]:
    """Reconstruct an estimated available PV series from daily official curtailed energy.

    The daily curtailed PV energy is distributed across the available timestamps
    of each day in proportion to the accepted PV profile. If the accepted PV
    profile sums to zero for a reported day, the curtailed energy is distributed
    evenly across daylight-style intervals with positive PV or, as a fallback,
    across all intervals in the day.
    """
    result = production_df.copy()
    result["pv_accepted_mw"] = result.get("pv_mw", 0.0).fillna(0.0)
    result["wind_accepted_mw"] = result.get("wind_mw", 0.0).fillna(0.0)
    result["pv_curtailed_mw_est"] = 0.0
    result["pv_available_mw"] = result["pv_accepted_mw"]
    result["res_available_mw"] = result["pv_available_mw"] + result["wind_accepted_mw"]
    warnings: list[str] = []
    if curtailment_df is None or curtailment_df.empty:
        warnings.append("Official curtailment data are not loaded, so accepted RES is used directly.")
        return result, warnings

    temp = result.copy()
    temp["date"] = pd.to_datetime(temp["timestamp"]).dt.date
    dt_hours = float(
        pd.to_datetime(temp["timestamp"]).sort_values().diff().dt.total_seconds().dropna().div(3600).mode().iloc[0]
    ) if len(temp) > 1 else 0.25
    curtailed_by_day = (
        curtailment_df.copy()
        .assign(date=pd.to_datetime(curtailment_df["date"], errors="coerce").dt.date)
        .groupby("date")["curtailed_pv_energy_mwh"]
        .sum(min_count=1)
        .fillna(0.0)
    )
    for day, curtailed_mwh in curtailed_by_day.items():
        mask = temp["date"] == day
        if not mask.any() or curtailed_mwh <= 0:
            continue
        accepted = temp.loc[mask, "pv_accepted_mw"].clip(lower=0)
        accepted_energy = accepted * dt_hours
        if float(accepted_energy.sum()) > 0:
            weights = accepted_energy / float(accepted_energy.sum())
        else:
            daylight_mask = accepted.index[(pd.to_datetime(temp.loc[mask, "timestamp"]).dt.hour.between(7, 17))]
            if len(daylight_mask) == 0:
                daylight_mask = accepted.index
            weights = pd.Series(0.0, index=accepted.index)
            weights.loc[daylight_mask] = 1.0 / len(daylight_mask)
            warnings.append(f"Curtailment for {day} was distributed using a fallback daylight weighting because accepted PV was zero.")
        curtailed_power = (curtailed_mwh * weights) / dt_hours
        temp.loc[mask, "pv_curtailed_mw_est"] = curtailed_power.values
    temp["pv_available_mw"] = temp["pv_accepted_mw"] + temp["pv_curtailed_mw_est"]
    temp["res_available_mw"] = temp["pv_available_mw"] + temp["wind_accepted_mw"]
    return temp.drop(columns=["date"]), warnings
