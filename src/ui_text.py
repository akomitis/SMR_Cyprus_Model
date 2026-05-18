"""Shared plain-language UI text and warning strings."""

from __future__ import annotations

IMPORTANT_WARNINGS = {
    "installed_capacity_not_direct": "Installed PV capacity is not used directly to calculate curtailment because PV output depends on irradiance, weather, orientation and system losses.",
    "official_reports_preferred": "Official curtailment reports provide estimated curtailed energy and are used as the preferred curtailment validation source.",
    "scenario_vs_official": "Scenario curtailment is simulated surplus under selected assumptions. It should be compared with official curtailment as an indication of scale, not as an exact reproduction of real TSOC operation.",
    "future_pv_stress_test": "Future PV multiplier cases are stress tests and not measured historical operation.",
}

CURTAILMENT_METHOD_NOTE = (
    "PV curtailment cannot be estimated directly by subtracting actual PV production from installed PV capacity, "
    "because photovoltaic output depends on irradiance, weather, orientation, temperature, degradation and system losses. "
    "Therefore, the study uses official curtailment reports where available. Actual accepted PV generation is obtained "
    "from the 2025 production dataset, while curtailed PV energy is obtained from the official daily curtailment reports. "
    "The estimated available PV energy is calculated as the sum of accepted and curtailed PV energy."
)

CURTAILMENT_SCALE_NOTE = (
    "Scenario curtailment and official curtailment are not identical concepts unless the scenario is calibrated to reproduce "
    "2025 operation. This comparison is used as a reference point for the scale of the real curtailment problem."
)

OFFICIAL_CURTAILMENT_SUMMARY_NOTE = (
    "The percentage from the PDF describes curtailed energy relative to the PDF's estimated daily PV energy values. "
    "For the annual system curtailment rate, the app also compares official curtailed energy with actual PV production from the 2025 production Excel."
)
