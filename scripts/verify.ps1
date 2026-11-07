$ProjectRoot = Split-Path -Parent $PSScriptRoot

Set-Location $ProjectRoot

Write-Host "Starting infrastructure verification..."

python main.py --mode verify

if ($LASTEXITCODE -ne 0) {
    Write-Host "Verification process encountered an error."
    exit 1
}

Write-Host "Verification process finished."
Write-Host "Review outputs/verification.json for results."
