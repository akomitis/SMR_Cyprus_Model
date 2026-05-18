# CySMR-Flex

A real-data operational assessment tool for evaluating Small Modular Reactor integration in the Cyprus electricity system under high renewable energy penetration.

## What the app does

- Imports Cyprus electricity system data
- Validates the dataset and checks internal system balance
- Imports official 2025 curtailment evidence from PDF, CSV, or Excel
- Analyses the real Cyprus baseline before any SMR is added
- Simulates SMR, battery, and flexible-demand scenarios
- Models simplified SMR availability and outage effects
- Calculates fossil generation, fuel use, and estimated CO2 emissions
- Quantifies ramping, reserve margin, contingency indicators, and capacity factors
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

Optional secondary export files can also be uploaded through the interface.

## Official Curtailment Data

CySMR-Flex supports official 2025 curtailment evidence through either:

- `CURTAILMENTS_2025.pdf`
- `curtailments_2025_extracted_summary.csv`
- `curtailments_2025_extracted_summary.xlsx`

The app:

- parses official curtailed RES/PV energy
- summarises daily and monthly curtailment
- combines official curtailed RES/PV energy with accepted PV generation from the 2025 production dataset
- estimates annual available PV generation
- compares simulated scenario curtailment with the official 2025 curtailment scale

Do not calculate curtailment by subtracting actual PV production from installed PV capacity. Installed capacity is used for plausibility and context, while official curtailment reports are used for curtailment estimation.

## Installed RES Capacity Assumptions

CySMR-Flex includes editable installed and approved RES capacity assumptions based on the EAC/TSOC RES hosting-capacity dashboard titled:

`ΔΥΝΑΜΙΚΟΤΗΤΑ ΥΠΟΔΟΧΗΣ ΑΠΕ-Η – 2025 Οκτώβριος 8`

Default values:

- PV distribution: `929 MW`
- Wind distribution: `2.4 MW`
- Wind transmission: `155.1 MW`
- Biomass distribution: `12.1 MW`
- Approved additional RES: `415.5 MW`

These values are used for:

- annual capacity-factor calculations
- plausibility checks on the scale of accepted PV and wind generation
- context for interpreting curtailment and future scenario results

They are not used directly to calculate curtailment.

## Capacity Factor and Curtailment Method

The production Excel is interpreted as accepted generation after curtailment.

The official curtailment PDF or extracted summary provides official curtailed RES/PV energy.

The app therefore calculates:

- accepted PV generation from the annual production dataset
- official curtailed RES/PV energy from the curtailment report
- estimated available PV generation as accepted PV generation plus official curtailed RES/PV energy
- accepted PV and wind capacity factors using installed capacity assumptions
- estimated available PV capacity factor using accepted plus curtailed PV energy

Installed capacity should not be used directly to estimate curtailment. It is a context and utilisation measure, not a substitute for official curtailment evidence.

## Main analytical features

- Dataset validation including timestep checks, missing periods, anomaly screening, and internal balance validation
- Official curtailment validation using PDF or extracted curtailment summary files
- Cyprus baseline characterisation including residual demand, daily profiles, duration curves, seasonal summaries, evening ramps, and capacity factors
- SMR scenarios for baseload, load-following, load-following with battery, battery-only flexibility, and flexible-demand extensions
- Simplified SMR availability modelling using no-outage, annual availability-factor, or staggered outage assumptions
- Simplified fossil fleet modelling using average fossil conversion or station and technology merit-order assumptions
- Ramping analysis for residual demand, fossil generation, SMR output, and evening ramps
- Simplified reserve margin and N-1 style contingency indicators for island-system discussion
- Optional flexible demand use cases for desalination, hydrogen electrolysis, or generic controllable demand
- Optional indicative cost context and adjustable weighted scenario scoring for comparison support

## Scenario Framework

CySMR-Flex uses a two-level scenario framework designed for thesis-grade reproducibility.

- Scenario categories group related cases such as baseline/reference, SMR operating strategy, SMR size sensitivity, high-PV future cases, flexible demand, and SMR flexibility sensitivity.
- Sub-scenarios are named preset cases inside each category.
- Predefined scenarios are locked so their assumptions cannot be changed accidentally.
- Custom scenarios are editable and intended for exploratory testing.
- The `Scenario Simulation` page is the main place where scenarios are selected and run.
- The `Model Assumptions` page is used to review preset assumptions or edit custom assumptions.

### Supported run modes

- Run one predefined scenario
- Run all scenarios in one category
- Run several selected scenarios together
- Run the recommended core thesis scenarios
- Run one custom scenario with editable assumptions

### Recommended workflow

1. Load and validate the annual 2025 dataset.
2. Run `S0` and `S1` first.
3. Run the Core Thesis Scenarios.
4. Run the SMR size sensitivity category.
5. Run the high-PV future category.
6. Use Custom only for exploratory testing.

Predefined scenarios are locked to ensure reproducible thesis results. Custom scenarios should be documented carefully.

## Scenario overview

- `S0`: Real baseline using measured 2025 operation where available
- `S1`: Renewable-plus-fossil reference dispatch
- `S1B`: Battery-only reference without SMR
- `S2`: Baseload SMR
- `S3`: Load-following SMR
- `S4`: Load-following SMR with battery
- `S5A` to `S5C`: SMR size sensitivity cases
- `S6A` to `S6C`: High-PV future stress-test cases
- `S7A` to `S7C`: Flexible-demand cases
- `S8A` to `S8C`: SMR flexibility sensitivity cases
- `CUSTOM`: Editable exploratory scenario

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
- The predefined SMR, storage, and flexibility presets combine measured Cyprus demand and renewable data with simulated operating assumptions
- Official curtailment reports are used as the preferred curtailment validation source
- Scenario curtailment is simulated surplus under selected assumptions and should be compared with official curtailment as an indication of scale, not as an exact operational reproduction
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
- Official PDF values are still estimates and may depend on reporting scope or PV category
- Future PV multipliers are scenario assumptions rather than measured historical data
