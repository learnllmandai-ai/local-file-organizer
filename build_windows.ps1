$ErrorActionPreference = "Stop"

$projectRoot = $PSScriptRoot
$workPath = Join-Path $env:TEMP ("TidyLocal-PyInstaller-" + [guid]::NewGuid().ToString("N"))
Push-Location $projectRoot
try {
    python -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) {
        throw "Dependency installation failed with exit code $LASTEXITCODE."
    }

    python -m PyInstaller --clean --noconfirm --workpath $workPath TidyLocal.spec
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller failed with exit code $LASTEXITCODE."
    }

    $executable = Join-Path $projectRoot "dist\TidyLocal\TidyLocal.exe"
    if (-not (Test-Path -LiteralPath $executable -PathType Leaf)) {
        throw "PyInstaller completed without producing $executable."
    }
    Write-Host "Built $executable"
}
finally {
    if (Test-Path -LiteralPath $workPath -PathType Container) {
        Remove-Item -LiteralPath $workPath -Recurse -Force
    }
    Pop-Location
}
