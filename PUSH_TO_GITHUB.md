# Push CySMR-Flex to GitHub

Windows PowerShell commands:

```powershell
cd C:\Users\andreas\Documents\SMR_Cyprus_Model
git status
git add .
git commit -m "Prepare CySMR-Flex for Streamlit deployment"
git branch -M main
git remote add origin https://github.com/akomitis/SMR_Cyprus_Model.git
git push -u origin main
```

If the remote already exists:

```powershell
git remote set-url origin https://github.com/akomitis/SMR_Cyprus_Model.git
git push -u origin main
```
