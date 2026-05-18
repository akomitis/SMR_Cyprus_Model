"""Readable markdown reporting for CySMR-Flex."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from .config import DEFAULT_REPORT_PATH
from .result_interpreter import (
    generate_cautions,
    generate_dashboard_findings,
    generate_plain_language_findings,
    identify_best_scenarios,
    interpret_curtailment_vs_scenarios,
    interpret_official_curtailment,
    interpret_scenario_summary,
)
from .table_formatting import format_dataframe_for_display
from .ui_text import CURTAILMENT_METHOD_NOTE


def _markdown_table(df: pd.DataFrame) -> str:
    if df is None or df.empty:
        return "No data available."
    headers = [str(col) for col in df.columns]
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for _, row in df.iterrows():
        lines.append("| " + " | ".join(str(row[col]) for col in df.columns) + " |")
    return "\n".join(lines)


def _bullet_lines(items: list[str]) -> str:
    return "\n".join(f"- {item}" for item in items) if items else "- No additional notes are available."


def generate_markdown_report(
    validation_summary: dict[str, Any] | None,
    assumptions: dict[str, Any],
    scenario_summary: pd.DataFrame | None,
    output_path: Path | str = DEFAULT_REPORT_PATH,
    *,
    official_curtailment_summary: dict[str, Any] | None = None,
    official_pv_validation: dict[str, Any] | None = None,
    monthly_curtailment_df: pd.DataFrame | None = None,
    official_vs_simulated_df: pd.DataFrame | None = None,
    capacity_factor_summary: dict[str, Any] | None = None,
    res_capacity_df: pd.DataFrame | None = None,
) -> Path:
    """Generate a thesis-friendly markdown report aligned with the dashboard."""
    report_path = Path(output_path)
    report_path.parent.mkdir(parents=True, exist_ok=True)

    source_file = validation_summary.get("source_file") if validation_summary else "Unknown"
    date_range = (
        f"{validation_summary.get('date_range_start')} to {validation_summary.get('date_range_end')}"
        if validation_summary
        else "Unknown"
    )
    timestep = validation_summary.get("time_resolution_detected") if validation_summary else "Unknown"
    row_count = validation_summary.get("number_of_rows") if validation_summary else "Unknown"

    scenario_table = _markdown_table(format_dataframe_for_display(scenario_summary)) if scenario_summary is not None and not scenario_summary.empty else "No scenario summary available."
    monthly_curtailment_table = _markdown_table(format_dataframe_for_display(monthly_curtailment_df)) if monthly_curtailment_df is not None and not monthly_curtailment_df.empty else "No monthly curtailment table available."
    compare_table = _markdown_table(format_dataframe_for_display(official_vs_simulated_df)) if official_vs_simulated_df is not None and not official_vs_simulated_df.empty else "No official-versus-simulated curtailment comparison available."
    res_capacity_table = _markdown_table(format_dataframe_for_display(res_capacity_df)) if res_capacity_df is not None and not res_capacity_df.empty else "No installed RES capacity assumptions table is available."
    capacity_factor_table = _markdown_table(format_dataframe_for_display(pd.DataFrame([capacity_factor_summary]))) if capacity_factor_summary else "No capacity factor summary is available."

    best = identify_best_scenarios(scenario_summary) if scenario_summary is not None else {}
    findings = generate_plain_language_findings(scenario_summary) if scenario_summary is not None else []
    dashboard_findings = generate_dashboard_findings(scenario_summary, official_curtailment_summary) if scenario_summary is not None else []
    cautions = generate_cautions(scenario_summary) if scenario_summary is not None else []
    interpretation = interpret_scenario_summary(scenario_summary) if scenario_summary is not None else "No scenario results available."
    official_findings = interpret_official_curtailment(official_curtailment_summary or {})
    compare_findings = interpret_curtailment_vs_scenarios(official_vs_simulated_df) if official_vs_simulated_df is not None else []

    official_summary_lines = "\n".join(
        [
            f"- Report days: {(official_curtailment_summary or {}).get('report_days', 'Not available')}",
            f"- Total officially curtailed RES/PV energy: {(official_curtailment_summary or {}).get('official_curtailed_res_pv_mwh', (official_curtailment_summary or {}).get('total_curtailed_pv_energy_mwh', 0)):,.0f} MWh" if official_curtailment_summary else "- Total officially curtailed RES/PV energy: Not available",
            f"- Weighted curtailment rate on reported days: {(official_curtailment_summary or {}).get('weighted_curtailment_rate_percent', 0):,.1f} %" if official_curtailment_summary else "- Weighted curtailment rate on reported days: Not available",
        ]
    )
    annual_validation_lines = "\n".join(
        [
            f"- Accepted PV generation: {(official_pv_validation or {}).get('actual_pv_generation_mwh', 0):,.0f} MWh" if official_pv_validation else "- Accepted PV generation: Not available",
            f"- Official curtailed RES/PV energy: {(official_pv_validation or {}).get('official_curtailed_res_pv_mwh', 0):,.0f} MWh" if official_pv_validation else "- Official curtailed RES/PV energy: Not available",
            f"- Estimated available PV generation: {(official_pv_validation or {}).get('official_available_pv_mwh', 0):,.0f} MWh" if official_pv_validation else "- Estimated available PV generation: Not available",
            f"- Annual official RES/PV curtailment rate: {(official_pv_validation or {}).get('annual_official_curtailment_rate_percent', 0):,.2f} %" if official_pv_validation else "- Annual official RES/PV curtailment rate: Not available",
        ]
    )

    content = f"""# CySMR-Flex Scenario Results Report

Generated timestamp: {datetime.now():%Y-%m-%d %H:%M:%S}

## 1. Results Overview

- Input file: {source_file}
- Date range: {date_range}
- Timestep: {timestep}
- Number of records: {row_count}
- Official curtailment data loaded: {"Yes" if official_curtailment_summary else "No"}
- Installed RES capacity assumptions loaded: {"Yes" if res_capacity_df is not None and not res_capacity_df.empty else "No"}

Measured baseline scenarios and simulated scenarios should be interpreted differently.

## 2. Installed RES Capacity and Capacity Factors

The installed RES capacity assumptions are used to calculate capacity factors and validate the scale of production. They are not used directly to estimate curtailment. Curtailment is assessed using official curtailment reports where available.

Accepted PV Capacity Factor = E_PV,accepted / (P_PV,installed x 8760) x 100

Estimated Available PV = E_PV,accepted + E_RES/PV,curtailed

Estimated Available PV Capacity Factor = E_PV,available / (P_PV,installed x 8760) x 100

Official RES/PV Curtailment Rate = E_RES/PV,curtailed / E_PV,available x 100

### Installed RES Capacity Assumptions

{res_capacity_table}

### Capacity Factor Summary

{capacity_factor_table}

## 3. Official Curtailment Data Summary

Official curtailment data were used to validate the scale of the RES/PV integration challenge in Cyprus. The production dataset provides accepted PV generation, while the curtailment report provides estimated curtailed RES/PV energy. Combining these datasets allows the calculation of estimated available PV generation and an annual curtailment rate.

{official_summary_lines}

{_bullet_lines(official_findings)}

## 4. Annual RES/PV Curtailment Calculation

{CURTAILMENT_METHOD_NOTE}

{annual_validation_lines}

## 5. Monthly Curtailment Pattern

{monthly_curtailment_table}

## 6. Scenario Comparison

{scenario_table}

## 7. Main Findings

{interpretation}

- Best scenario for fossil reduction: {best.get("fossil_reduction", "Not available")}
- Best scenario for curtailment reduction: {best.get("curtailment", "Not available")}
- Best scenario for CO2 reduction: {best.get("co2", "Not available")}
- Best overall balance: {best.get("overall_balance", "Not available")}

{_bullet_lines(dashboard_findings + findings)}

## 8. Official vs Simulated Curtailment Comparison

{compare_table}

{_bullet_lines(compare_findings)}

## 9. Grid-Operation Screening Context

- Grid-operation issues such as reserve margin, contingency size, and synchronous-equivalent support are represented through screening-level indicators rather than dynamic stability simulation.
- Grid-forming BESS support is treated as an indicative operational assumption, not proof of system stability.

## 10. Limitations

- Official curtailment values are still estimates rather than direct physical meter readings.
- The uploaded curtailment report primarily documents PV generation curtailment within the wider RES-E generation restriction context. Wind curtailment is only included if separate official wind curtailment data are provided.
- Extracted PDF values depend on the report format remaining sufficiently consistent.
- Official curtailment and simulated curtailment are not identical concepts unless scenario assumptions match actual 2025 operation.
- Installed capacity is used for capacity factor and plausibility checks, not direct curtailment calculation.
- The model remains a simplified operational energy-balance simulation.
- No transient stability, power-flow, licensing, or detailed unit-commitment analysis is performed.
- Fossil fuel and CO2 estimates remain indicative and assumption-dependent.

## Assumptions Snapshot

```json
{json.dumps(assumptions, indent=2, ensure_ascii=False)}
```

## Additional Cautions

{_bullet_lines(cautions)}
"""
    report_path.write_text(content, encoding="utf-8")
    return report_path
