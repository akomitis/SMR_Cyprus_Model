# Deploying CySMR-Flex to Streamlit Community Cloud

## 1. Prepare GitHub repository

Make sure the repository contains:

- `app.py`
- `requirements.txt`
- `src/`
- `assumptions/`
- `README.md`
- `DEPLOYMENT.md`

Do not commit:

- raw Excel data
- processed CSV data
- output files

## 2. Push to GitHub

Commands:

```bash
git init
git add .
git commit -m "Initial CySMR-Flex Streamlit app"
git branch -M main
git remote add origin https://github.com/akomitis/SMR_Cyprus_Model.git
git push -u origin main
```

If the remote already exists, use:

```bash
git remote -v
git push
```

## 3. Streamlit Community Cloud deploy settings

On the deploy page use:

Repository:  
`akomitis/SMR_Cyprus_Model`

Branch:  
`main`

Main file path:  
`app.py`

App URL:  
`cysmr-flex`

## 4. After deployment

Open the app and go to:

`Data Import and Validation`

Upload:

`Ημερήσια Παραγωγή Ηλεκτρικού Συστήματος - 2025.xlsx`

Then:

- Parse the dataset
- Validate it
- Run scenarios
- Export results

## 5. Troubleshooting

If deployment fails:

1. Open `Manage app -> Logs`
2. Check missing packages
3. Add missing packages to `requirements.txt`
4. Commit and push again
5. Reboot the app

Common issues:

- Wrong branch name: use `main` or `master` correctly
- Wrong main file path: use `app.py` if `app.py` is in repo root
- Missing `requirements.txt`
- Package imported in code but missing from `requirements.txt`
- App expects a local data file that is not in the repository
- Large files committed accidentally
