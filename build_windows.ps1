$ErrorActionPreference = "Stop"

python -m pip install -r requirements.txt
python -m PyInstaller --clean --noconfirm TidyLocal.spec
Write-Host "Built dist\TidyLocal\TidyLocal.exe"
