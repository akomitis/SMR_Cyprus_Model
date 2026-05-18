# CySMR-Flex

A real-data operational assessment tool for evaluating Small Modular Reactor integration in the Cyprus electricity system under high renewable energy penetration.

## What the app does
- Imports Cyprus electricity system data
- Validates the dataset
- Analyses the real baseline
- Simulates SMR scenarios
- Calculates fossil generation, fuel use and CO2 emissions
- Exports thesis-ready tables and figures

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

The preferred dataset is:

`Ημερήσια Παραγωγή Ηλεκτρικού Συστήματος - 2025.xlsx`

For local runs, place it in:

`data_raw/`

For Streamlit Cloud, upload it through the `Data Import and Validation` page.

## Deployment

Refer to [DEPLOYMENT.md](./DEPLOYMENT.md).

## Outputs

The app writes generated outputs to:

- `outputs/figures/` for PNG charts
- `outputs/tables/` for summary tables and CSV files
- `outputs/scenarios/` for raw scenario result files
- `outputs/reports/` for markdown and human-readable Excel reports

## Limitations

- The tool is an energy-balance dispatch model
- It does not perform transient stability modelling
- It does not perform nuclear safety or licensing analysis
- Fuel use and CO2 estimates depend on assumptions
- Future PV multipliers are scenario assumptions rather than measured historical data
