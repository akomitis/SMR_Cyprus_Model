# Push CySMR-Flex to GitHub

Windows PowerShell commands:

```powershell
cd C:\Users\andreas\Documents\SMR_Cyprus_Model

git status
git add .
git commit -m "Finalize CySMR-Flex thesis dashboard"
git branch -M main

git remote -v

# If origin does not exist:
git remote add origin https://github.com/akomitis/SMR_Cyprus_Model.git

# If origin exists but is wrong:
git remote set-url origin https://github.com/akomitis/SMR_Cyprus_Model.git

git push -u origin main
```

If the app is already deployed on Streamlit Community Cloud, pushing to GitHub will trigger redeployment automatically or allow a manual reboot from `Manage App`.
