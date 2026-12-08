# Pulls the latest code from GitHub and restarts the bot. Run in an Administrator PowerShell on the server:
#
#   powershell -ExecutionPolicy Bypass -File C:\nebulizer\deploy\windows\update.ps1
#
# Your .env (token) and game.db (the save) aren't in git, so a pull never touches them.
param([string]$App = "C:\nebulizer")
$ErrorActionPreference = "Stop"
& "C:\Program Files\Git\cmd\git.exe" -c safe.directory=* -C $App pull --ff-only
if ($LASTEXITCODE -ne 0) { throw "git pull failed" }
& (Join-Path $App "deploy\windows\install.ps1") -App $App
