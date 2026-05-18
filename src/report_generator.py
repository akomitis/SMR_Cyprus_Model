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


def _friendly_table(summary_df: pd.DataFrame) -> pd.DataFrame:
    return summary_df.rename(columns={col: KPI_LABELS.get(col, prettify_label(col)) for col in summary_df.columns})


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
    dataset_confidence = "High confidence - measured dataset" if validation_summary else "Unknown confidence"
    if scenario_summary is not None and not scenario_summary.empty and (scenario_summary.get("pv_multiplier", pd.Series([1.0])) != 1.0).any():
        dataset_confidence = "Medium or low confidence - future stress-test assumption in one or more scenarios"
    summary_table = _markdown_table(_friendly_table(scenario_summary)) if scenario_summary is not None and not scenario_summary.empty else "No scenario summary available."
    best = identify_best_scenarios(scenario_summary) if scenario_summary is not None else {}
    findings = generate_plain_language_findings(scenario_summary) if scenario_summary is not None else []
    cautions = generate_cautions(scenario_summary) if scenario_summary is not None else []
    interpretation = interpret_scenario_summary(scenario_summary) if scenario_summary is not None else "No scenario results available."
    content = f"""# CySMR-Flex Scenario Results Report

Generated timestamp: {datetime.now():%Y-%m-%d %H:%M:%S}

## Dataset Summary

- Input file: {source_file}
- Date range: {date_range}
- Timestep: {timestep}
- Number of records: {row_count}
- Dataset confidence level: {dataset_confidence}

## Measured and Simulated Distinction

- S0 represents the measured baseline dataset.
- S1 is a simulated residual reference based on measured electricity demand and renewable generation.
- S2 to S8 combine measured system data with simulated SMR, battery, flexible demand, or future PV assumptions.

## Assumptions Summary

```json
{json.dumps(assumptions, indent=2, ensure_ascii=False)}
```

## Scenario Summary

{summary_table}

## Plain-Language Interpretation

{interpretation}

- Best scenario for fossil reduction: {best.get("fossil_reduction", "Not available")}
- Best scenario for curtailment: {best.get("curtailment", "Not available")}
- Best scenario for CO2 reduction: {best.get("co2", "Not available")}
- Best overall balance: {best.get("overall_balance", "Not available")}

## Supporting Findings

{chr(10).join(f"- {item}" for item in findings) if findings else "- No additional findings were generated."}

## Interpretation Boundaries

- No nuclear licensing assessment
- No reactor core design
- No transient stability or power-flow analysis
- No detailed unit commitment
- No market price modelling
- Fossil fuel and CO2 values are indicative
- Future PV cases are scenario assumptions
- Flexible demand is simplified

## Cautions

{chr(10).join(f"- {item}" for item in cautions) if cautions else "- No major caution messages were generated."}
"""
    report_path.write_text(content, encoding="utf-8")
    return report_path
