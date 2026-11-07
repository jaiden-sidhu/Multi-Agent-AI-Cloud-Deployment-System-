$ProjectRoot = Split-Path -Parent $PSScriptRoot

Set-Location $ProjectRoot

Write-Host "Starting agent-assisted deployment..."

python main.py --mode deploy

if ($LASTEXITCODE -ne 0) {
    Write-Host "Deployment process failed."
    exit 1
}

Write-Host "Deployment process finished."
Write-Host "Review outputs/deployment.json for details."
