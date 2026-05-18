"""Weighted scenario scoring for decision-support comparison."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass
class ScoreWeights:
    fossil_generation_reduction: float = 0.30
    co2_reduction: float = 0.25
    curtailment_reduction: float = 0.20
    peak_fossil_reduction: float = 0.15
    smr_utilisation_quality: float = 0.10


def _normalise(series: pd.Series, lower_is_better: bool = True) -> pd.Series:
    if series.nunique(dropna=False) <= 1:
        return pd.Series(100.0, index=series.index)
    minimum = series.min()
    maximum = series.max()
    if lower_is_better:
        return 100 * (maximum - series) / (maximum - minimum)
    return 100 * (series - minimum) / (maximum - minimum)


def _utilisation_score(series: pd.Series) -> pd.Series:
    score = pd.Series(0.0, index=series.index)
    for idx, value in series.fillna(0).items():
        if 70 <= value <= 95:
            score.loc[idx] = 100.0
        elif value < 70:
            score.loc[idx] = max(0.0, 100 * value / 70)
        else:
            score.loc[idx] = max(0.0, 100 - (value - 95) * 5)
    return score


def calculate_scenario_scores(summary_df: pd.DataFrame, weights: ScoreWeights) -> pd.DataFrame:
    """Calculate weighted scenario scores."""
    result = summary_df.copy()
    weight_sum = sum(vars(weights).values()) or 1.0
    norm = {k: v / weight_sum for k, v in vars(weights).items()}
    result["score_fossil"] = _normalise(result["total_fossil_mwh"], lower_is_better=True)
    result["score_co2"] = _normalise(result["total_co2_tonnes"], lower_is_better=True)
    result["score_curtailment"] = _normalise(result["total_curtailment_mwh"], lower_is_better=True)
    result["score_peak"] = _normalise(result["peak_fossil_needed_mw"], lower_is_better=True)
    utilisation_source = result["smr_utilisation_percent"] if "smr_utilisation_percent" in result.columns else pd.Series(0.0, index=result.index)
    result["score_smr_utilisation"] = _utilisation_score(utilisation_source)
    result["weighted_total_score"] = (
        result["score_fossil"] * norm["fossil_generation_reduction"]
        + result["score_co2"] * norm["co2_reduction"]
        + result["score_curtailment"] * norm["curtailment_reduction"]
        + result["score_peak"] * norm["peak_fossil_reduction"]
        + result["score_smr_utilisation"] * norm["smr_utilisation_quality"]
    )
    return result.sort_values("weighted_total_score", ascending=False).reset_index(drop=True)
