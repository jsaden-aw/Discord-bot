# Sets up (or updates) Nebulizer on a Windows Server. Safe to run again: deploy\windows\update.ps1 runs it after
# every git pull. Run it in an *Administrator* PowerShell:
#
#   powershell -ExecutionPolicy Bypass -File C:\nebulizer\deploy\windows\install.ps1                # bot only
#   powershell -ExecutionPolicy Bypass -File C:\nebulizer\deploy\windows\install.ps1 -Web 203.0.113.7
#
# On a fresh server it can also be downloaded and run on its own (see docs\HOSTING.md): it installs Git and clones
# the repo into C:\nebulizer first.
#
# What it does: installs Python 3.12 and Git if missing, installs the bot's packages, and registers a scheduled task
# "Nebulizer" that runs the bot at boot as the low-privilege LOCAL SERVICE account and brings it back within
# 5 minutes if it ever stops. With -Web it also serves the web pages over HTTPS with Caddy, at
# https://<ip>.sslip.io (or your own domain). It never reads your bot token.
param(
    [string]$Web = "",
    [string]$App = "C:\nebulizer",
    [string]$Repo = "https://github.com/jsaden-aw/Discord-bot.git"
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"  # Invoke-WebRequest is very slow with the progress bar on
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { throw "Run this in an Administrator PowerShell (right-click PowerShell > Run as administrator)." }

$Py = "C:\Program Files\Python312\python.exe"
$Git = "C:\Program Files\Git\cmd\git.exe"
$LocalService = "*S-1-5-19"  # the LOCAL SERVICE account, by its well-known id

function Get-File($url, $name) {
    $out = Join-Path $env:TEMP $name
    Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $out
    return $out
}

function Get-LatestAsset($repo, $pattern) {
    $rel = Invoke-RestMethod -UseBasicParsing "https://api.github.com/repos/$repo/releases/latest"
    $asset = $rel.assets | Where-Object { $_.name -match $pattern } | Select-Object -First 1
    if (-not $asset) { throw "Couldn't find a download for $repo" }
    return $asset.browser_download_url
}

# ---------------------------------------------------------------- Git and the code
if (-not (Test-Path $Git)) {
    Write-Host "==> Installing Git"
    $exe = Get-File (Get-LatestAsset "git-for-windows/git" '^Git-[\d.]+-64-bit\.exe$') "git-setup.exe"
    Start-Process $exe -ArgumentList "/VERYSILENT", "/NORESTART", "/SUPPRESSMSGBOXES" -Wait
}
if (-not (Test-Path (Join-Path $App "bot.py"))) {
    Write-Host "==> Downloading the bot into $App"
    & $Git clone $Repo $App
    if ($LASTEXITCODE -ne 0) { throw "git clone failed" }
}

# ---------------------------------------------------------------- Python
if (-not (Test-Path $Py)) {
    Write-Host "==> Installing Python 3.12"
    $exe = Get-File "https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe" "python-setup.exe"
    Start-Process $exe -ArgumentList "/quiet", "InstallAllUsers=1", "PrependPath=1", "Include_test=0" -Wait
    if (-not (Test-Path $Py)) { throw "Python didn't install" }
}
Write-Host "==> Python packages"
# Installed into this server's Python (no venv): then the scheduled task runs python.exe itself, so stopping the
# task really stops the bot.
& $Py -m pip install -q --upgrade pip
& $Py -m pip install -q -r (Join-Path $App "requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }

# ---------------------------------------------------------------- settings file and permissions
$envFile = Join-Path $App ".env"
if (-not (Test-Path $envFile)) {
    Copy-Item (Join-Path $App ".env.example") $envFile
    Write-Host "==> Made $envFile from .env.example"
}
# The bot account may change its own files (game.db, bot.log); only admins and the bot can read the token file.
icacls $App /grant "${LocalService}:(OI)(CI)M" /T /Q | Out-Null
icacls $envFile /inheritance:r /grant:r "*S-1-5-32-544:F" "*S-1-5-18:F" "${LocalService}:R" /Q | Out-Null

function Set-EnvLine($key, $value) {
    # Edits one non-secret line, keeping the file as UTF-8 without a BOM (a BOM would hide the first setting).
    $lines = [IO.File]::ReadAllLines($envFile)
    $found = $false
    $lines = foreach ($l in $lines) { if ($l -match "^$key=") { $found = $true; "$key=$value" } else { $l } }
    if (-not $found) { $lines = @($lines) + "$key=$value" }
    [IO.File]::WriteAllLines($envFile, [string[]]$lines, (New-Object Text.UTF8Encoding $false))
}

# ---------------------------------------------------------------- HTTPS for the web pages (optional)
if ($Web) {
    $site = if ($Web -match '^\d+\.\d+\.\d+\.\d+$') { "$Web.sslip.io" } else { $Web }
    $caddyDir = "C:\caddy"
    $caddy = Join-Path $caddyDir "caddy.exe"
    if (-not (Test-Path $caddy)) {
        Write-Host "==> Installing Caddy (HTTPS)"
        New-Item -ItemType Directory -Force $caddyDir | Out-Null
        $zip = Get-File (Get-LatestAsset "caddyserver/caddy" '_windows_amd64\.zip$') "caddy.zip"
        Expand-Archive $zip -DestinationPath $caddyDir -Force
    }
    $conf = Join-Path $caddyDir "Caddyfile"
    [IO.File]::WriteAllText($conf, "$site {`n`treverse_proxy 127.0.0.1:8080`n}`n", (New-Object Text.UTF8Encoding $false))
    icacls $caddyDir /grant "${LocalService}:(OI)(CI)RX" /T /Q | Out-Null
    foreach ($port in 80, 443) {
        if (-not (Get-NetFirewallRule -DisplayName "Nebulizer web $port" -ErrorAction SilentlyContinue)) {
            New-NetFirewallRule -DisplayName "Nebulizer web $port" -Direction Inbound -Protocol TCP -LocalPort $port `
                -Action Allow | Out-Null
        }
    }
    $action = New-ScheduledTaskAction -Execute $caddy -Argument "run --config `"$conf`"" -WorkingDirectory $caddyDir
    $principal = New-ScheduledTaskPrincipal -UserId "NT AUTHORITY\LOCAL SERVICE" -LogonType ServiceAccount
    $settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew `
        -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -StartWhenAvailable
    $triggers = @((New-ScheduledTaskTrigger -AtStartup),
                  (New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5) `
                      -RepetitionDuration (New-TimeSpan -Days 3650)))
    Register-ScheduledTask -TaskName "Nebulizer-Web" -Action $action -Trigger $triggers -Principal $principal `
        -Settings $settings -Force | Out-Null
    Stop-ScheduledTask -TaskName "Nebulizer-Web" -ErrorAction SilentlyContinue
    Start-ScheduledTask -TaskName "Nebulizer-Web"
    Set-EnvLine "PUBLIC_URL" "https://$site"
    Write-Host "==> Web pages: https://$site"
}

# ---------------------------------------------------------------- the bot's scheduled task
Write-Host "==> Scheduled task 'Nebulizer'"
$action = New-ScheduledTaskAction -Execute $Py -Argument "bot.py" -WorkingDirectory $App
$principal = New-ScheduledTaskPrincipal -UserId "NT AUTHORITY\LOCAL SERVICE" -LogonType ServiceAccount
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew `
    -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -StartWhenAvailable
# At boot, plus every 5 minutes: if the bot is running that check does nothing, if it stopped it starts it again.
$triggers = @((New-ScheduledTaskTrigger -AtStartup),
              (New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5) `
                  -RepetitionDuration (New-TimeSpan -Days 3650)))
Register-ScheduledTask -TaskName "Nebulizer" -Action $action -Trigger $triggers -Principal $principal `
    -Settings $settings -Force | Out-Null
Stop-ScheduledTask -TaskName "Nebulizer" -ErrorAction SilentlyContinue
# Make sure the old bot is really gone: if a copy outlives the task, the restart below is skipped (IgnoreNew) and the
# old code keeps running. Its web server then 404s on pages added since, while their new files show in the menu.
Start-Sleep -Seconds 2
Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" |
    Where-Object { $_.CommandLine -and $_.CommandLine -like "*bot.py*" } |
    ForEach-Object {
        Write-Host "==> Stopping an old bot process ($($_.ProcessId))"
        Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
    }
Start-Sleep -Seconds 2

$token = Select-String -Path $envFile -Pattern '^DISCORD_TOKEN=(paste-your-bot-token-here)?\s*$' -Quiet
if ($token) {
    Disable-ScheduledTask -TaskName "Nebulizer" | Out-Null  # nothing to log in with yet
    Write-Host ""
    Write-Host "!! Almost done: put your bot token in the settings file, then start the bot:"
    Write-Host "     notepad $envFile          (set DISCORD_TOKEN=..., then save)"
    Write-Host "     Enable-ScheduledTask Nebulizer; Start-ScheduledTask Nebulizer"
} else {
    Enable-ScheduledTask -TaskName "Nebulizer" | Out-Null
    Start-ScheduledTask -TaskName "Nebulizer"
    Write-Host ""
    Write-Host "==> Nebulizer is running. Log: Get-Content $App\bot.log -Tail 20 -Wait"
}
