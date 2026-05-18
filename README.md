# CySMR-Flex

A real-data operational assessment tool for evaluating Small Modular Reactor integration in the Cyprus electricity system under high renewable energy penetration.

## What the app does

- Imports Cyprus electricity system data
- Validates the dataset and checks internal system balance
- Analyses the real Cyprus baseline before any SMR is added
- Simulates SMR, battery, and flexible-demand scenarios
- Models simplified SMR availability and outage effects
- Calculates fossil generation, fuel use, and estimated CO2 emissions
- Quantifies ramping, reserve margin, and contingency indicators
- Adds optional indicative cost context and weighted scenario scoring
- Exports thesis-ready tables, figures, and reports

## Local installation

```bash
git clone https://github.com/akomitis/SMR_Cyprus_Model.git
cd SMR_Cyprus_Model
python -m venv .venv
```

Windows PowerShell:

```powershell
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Linux or macOS:

```bash
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

## Data input

The preferred annual dataset is:

`Ημερήσια Παραγωγή Ηλεκτρικού Συστήματος - 2025.xlsx`

For local runs, place it in:

`data_raw/`

For Streamlit Community Cloud, upload it through the `Data Import and Validation` page.

Optional secondary export files and optional curtailment-validation files can also be uploaded through the interface.

## Main analytical features

- Dataset validation including timestep checks, missing periods, anomaly screening, and internal balance validation
- Cyprus baseline characterisation including residual demand, daily profiles, duration curves, seasonal summaries, and evening ramps
- SMR scenarios for baseload, load-following, load-following with battery, battery-only flexibility, and flexible-demand extensions
- Simplified SMR availability modelling using no-outage, annual availability-factor, or staggered outage assumptions
- Simplified fossil fleet modelling using average fossil conversion or station and technology merit-order assumptions
- Ramping analysis for residual demand, fossil generation, SMR output, and evening ramps
- Simplified reserve margin and N-1 style contingency indicators for island-system discussion
- Optional flexible demand use cases for desalination, hydrogen electrolysis, or generic controllable demand
- Optional indicative cost context and adjustable weighted scenario scoring for comparison support

## Scenario overview

- `S0`: Real baseline using measured 2025 operation where available
- `S1`: Renewable-plus-fossil reference dispatch
- `S2`: Baseload SMR
- `S3`: Load-following SMR
- `S4`: Load-following SMR with battery
- `S5`: Sensitivity analysis
- `S6`: Battery-only flexibility case
- `S7`: Load-following SMR with flexible demand
- `S8`: Load-following SMR with battery and flexible demand

## Outputs

The app writes generated outputs to:

- `outputs/figures/` for PNG charts
- `outputs/tables/` for summary tables and CSV files
- `outputs/scenarios/` for raw scenario result files
- `outputs/reports/` for markdown and human-readable Excel reports

Key generated report files include:

- `outputs/reports/cysmr_flex_results_report.md`
- `outputs/reports/cysmr_flex_human_readable_results.xlsx`

## Deployment

Refer to [DEPLOYMENT.md](./DEPLOYMENT.md).

## Interpretation guidance

- `S0` is the measured baseline where available data are shown directly
- `S1` is the simulated renewable-plus-fossil reference case
- `S2` to `S8` combine measured Cyprus demand and renewable data with simulated SMR, battery, outage, flexible-demand, and stress-test assumptions
- PV growth cases are future stress tests and should not be interpreted as measured historical operation
- Cost outputs are contextual indicators only and should not be treated as a full techno-economic assessment

## Limitations

- The tool is an energy-balance dispatch model
- It does not perform transient stability modelling
- It does not perform nuclear safety or licensing analysis
- It does not perform detailed unit commitment or market price modelling
- Fuel use and CO2 estimates depend on assumptions
- Reserve margin and contingency outputs are simplified indicators, not formal reliability studies
- Flexible demand outputs do not model water network, hydrogen storage, or downstream infrastructure constraints
- Future PV multipliers are scenario assumptions rather than measured historical data
