"""Readable markdown reporting for CySMR-Flex."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from .config import DEFAULT_REPORT_PATH
from .result_interpreter import generate_cautions, generate_plain_language_findings, identify_best_scenarios, interpret_scenario_summary
from .ui_labels import KPI_LABELS, prettify_label


def _markdown_table(df: pd.DataFrame) -> str:
    headers = [str(col) for col in df.columns]
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for _, row in df.iterrows():
        lines.append("| " + " | ".join(str(row[col]) for col in df.columns) + " |")
    return "\n".join(lines)


def _friendly_scenario_table(summary_df: pd.DataFrame) -> pd.DataFrame:
    renamed = summary_df.rename(columns={col: KPI_LABELS.get(col, prettify_label(col)) for col in summary_df.columns})
    return renamed


def generate_markdown_report(
    validation_summary: dict[str, Any] | None,
    assumptions: dict[str, Any],
    scenario_summary: pd.DataFrame | None,
    output_path: Path | str = DEFAULT_REPORT_PATH,
) -> Path:
    report_path = Path(output_path)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    source_file = validation_summary.get("source_file") if validation_summary else "Unknown"
    date_range = f"{validation_summary.get('date_range_start')} to {validation_summary.get('date_range_end')}" if validation_summary else "Unknown"
    timestep = validation_summary.get("time_resolution_detected") if validation_summary else "Unknown"
    row_count = validation_summary.get("number_of_rows") if validation_summary else "Unknown"
    summary_table = _markdown_table(_friendly_scenario_table(scenario_summary)) if scenario_summary is not None and not scenario_summary.empty else "No scenario summary available."
    best = identify_best_scenarios(scenario_summary) if scenario_summary is not None else {}
    findings = generate_plain_language_findings(scenario_summary) if scenario_summary is not None else []
    cautions = generate_cautions(scenario_summary) if scenario_summary is not None else []
    interpretation = interpret_scenario_summary(scenario_summary) if scenario_summary is not None else "No scenario results available."

    smr = assumptions["smr"]
    battery = assumptions["battery"]
    fossil = assumptions["fossil"]
    assumptions_summary = {
        "smr_modules": smr["default_modules"],
        "smr_capacity_mw": smr["default_modules"] * smr["module_mw"],
        "smr_minimum_output_fraction": smr["min_output_fraction"],
        "smr_ramp_rate_fraction_per_hour": smr["ramp_rate_fraction_per_hour"],
        "battery_power_mw": battery["power_mw"],
        "battery_energy_mwh": battery["energy_mwh"],
        "fossil_mode": fossil["mode"],
    }

    content = f"""# CySMR-Flex Scenario Results Report

## Dataset Summary

- Input file: {source_file}
- Date range: {date_range}
- Timestep: {timestep}
- Number of records: {row_count}

## Assumptions Summary

```json
{json.dumps(assumptions_summary, indent=2, ensure_ascii=False)}
```

## Scenario Summary Table

{summary_table}

## Plain-Language Interpretation

{interpretation}

- Best scenario for fossil reduction: {best.get("fossil_reduction", "Not available")}
- Best scenario for curtailment reduction: {best.get("curtailment", "Not available")}
- Best scenario for CO2 reduction: {best.get("co2", "Not available")}

## Main Conclusion

{interpretation}

## Supporting Findings

{chr(10).join(f"- {item}" for item in findings) if findings else "- No additional findings were generated."}

## Limitations

- This is an operational energy-balance model rather than a transient grid stability model.
- It does not perform nuclear licensing analysis or detailed unit commitment.
- Fuel use and CO2 results are indicative estimates based on assumptions rather than plant-level measurements.
- Future PV multiplier cases are scenario assumptions rather than measured historical operation.

## Cautions

{chr(10).join(f"- {item}" for item in cautions) if cautions else "- No major caution messages were generated."}

Generated timestamp: {datetime.now():%Y-%m-%d %H:%M:%S}
"""
    report_path.write_text(content, encoding="utf-8")
    return report_path
