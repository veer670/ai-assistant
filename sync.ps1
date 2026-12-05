# Save all changes to GitHub in one go:  .\sync.ps1 "what I changed"
param([string]$msg = "update")
Set-Location $PSScriptRoot

git pull --rebase origin main
git add -A
git commit -m "$msg"
git push origin main
Write-Host "Synced with https://github.com/veer670/ai-assistant" -ForegroundColor Green
