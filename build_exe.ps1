param(
  [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

try {
  & $Python -m PyInstaller --version | Out-Null
} catch {
  Write-Host "PyInstaller is not installed for this Python."
  Write-Host "Install it with: $Python -m pip install pyinstaller"
  exit 1
}

& $Python -m PyInstaller `
  --clean `
  --noconfirm `
  --name CS2ArbitrageToolkit `
  --onefile `
  --windowed `
  --add-data "app/static;app/static" `
  --add-data "data/pattern_templates.json;data" `
  --add-data "data/watchlists;data/watchlists" `
  --collect-submodules webview `
  --hidden-import app.main `
  --hidden-import app.agent `
  --hidden-import app.ai `
  --hidden-import app.search_resolver_ai `
  --hidden-import app.quote_sheet `
  --hidden-import app.market_universe `
  --hidden-import webview `
  --hidden-import webview.platforms.edgechromium `
  --hidden-import webview.platforms.winforms `
  --hidden-import pythonnet `
  --hidden-import clr_loader `
  --hidden-import uvicorn `
  --hidden-import uvicorn.loops.auto `
  --hidden-import uvicorn.protocols.http.auto `
  --hidden-import uvicorn.protocols.websockets.auto `
  launcher.py

Write-Host "Built: $Root\dist\CS2ArbitrageToolkit.exe"
Write-Host "Keep your .env next to the exe, or start the exe from the project folder."
