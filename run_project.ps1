$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

Push-Location $Root
try {
  $PythonCommand = Get-Command python -ErrorAction SilentlyContinue
  if (-not $PythonCommand) {
    throw "Python was not found. Install Python 3.10+ or replace 'python' with your Python executable."
  }

  $Python = $PythonCommand.Source
  & $Python src\process_data.py --limit 50000 --refresh
  Write-Host ""
  Write-Host "Starting dashboard at http://localhost:8765"
  & $Python -m http.server 8765 -d dashboard
}
finally {
  Pop-Location
}
