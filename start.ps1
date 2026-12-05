# JARVIS launcher - run from this folder:  .\start.ps1
Set-Location $PSScriptRoot

# ---- refresh PATH so a just-installed Python is visible without reopening PowerShell
$env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")

# ---- find a real Python (skip the Microsoft Store fake one)
$py = $null
foreach ($cmd in @("py", "python")) {
    $found = Get-Command $cmd -ErrorAction SilentlyContinue
    if ($found -and $found.Source -notlike "*WindowsApps*") { $py = $found.Source; break }
}
if (-not $py) {
    # common install folders (winget / python.org installer)
    $candidates = Get-ChildItem -Path "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe", "$env:ProgramFiles\Python3*\python.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending
    if ($candidates) { $py = $candidates[0].FullName }
}
if (-not $py) {
    Write-Host ""
    Write-Host "Python is not installed." -ForegroundColor Red
    Write-Host "Install it with:   winget install -e --id Python.Python.3.12" -ForegroundColor Yellow
    Write-Host "Then CLOSE this PowerShell, open a new one, and run .\start.ps1 again." -ForegroundColor Yellow
    exit 1
}
Write-Host "Using Python: $py" -ForegroundColor DarkGray

# ---- virtual environment
if (-not (Test-Path ".\venv\Scripts\python.exe")) {
    if (Test-Path ".\venv") { Remove-Item ".\venv" -Recurse -Force }
    Write-Host "Creating virtual environment..." -ForegroundColor Cyan
    & $py -m venv venv
    if (-not (Test-Path ".\venv\Scripts\python.exe")) {
        Write-Host "Could not create the virtual environment. See the error above." -ForegroundColor Red
        exit 1
    }
}
$vpy = ".\venv\Scripts\python.exe"

Write-Host "Installing / checking packages (first time takes 1-2 min)..." -ForegroundColor Cyan
& $vpy -m pip install -q --upgrade pip
& $vpy -m pip install -q -r requirements.txt
if ($LASTEXITCODE -ne 0) { Write-Host "Package install failed. Check your internet and try again." -ForegroundColor Red; exit 1 }

# ---- .env with API key
if (-not (Test-Path ".\.env")) {
    Copy-Item ".env.example" ".env"
    Write-Host ""
    Write-Host "Created .env - paste your GEMINI_API_KEY in Notepad, save, then run .\start.ps1 again." -ForegroundColor Yellow
    notepad .env
    exit
}

Write-Host ""
Write-Host "  JARVIS is starting at  http://localhost:5050" -ForegroundColor Green
Write-Host "  (keep this window open, press Ctrl+C to stop)" -ForegroundColor DarkGray
Write-Host ""
Start-Process "http://localhost:5050"
& $vpy -m uvicorn server:app --host 127.0.0.1 --port 5050 --reload
