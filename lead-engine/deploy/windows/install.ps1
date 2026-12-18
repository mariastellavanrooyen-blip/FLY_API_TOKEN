# Seamwise Lead Engine: install or update on a Windows 10/11 laptop. Run via install.cmd.
# Everything goes in %LOCALAPPDATA%\SeamwiseLeads (no admin rights needed):
#   app\  the program    venv\  its Python    data\  your leads and local backups    settings.env
$ErrorActionPreference = "Stop"
$Src  = (Resolve-Path "$PSScriptRoot\..\..").Path          # the lead-engine folder
$Home_ = Join-Path $env:LOCALAPPDATA "SeamwiseLeads"
$App  = Join-Path $Home_ "app"
$Venv = Join-Path $Home_ "venv"
$Settings = Join-Path $Home_ "settings.env"
$TaskName = "Seamwise Lead Engine"
$Url = "http://localhost:8000"

function Step($t) { Write-Host ""; Write-Host "== $t" -ForegroundColor Cyan }

Step "Looking for Python 3.10 or newer"
function Find-Python {
    foreach ($c in @("py -3", "python")) {
        try {
            $v = & ([scriptblock]::Create("$c -c `"import sys; print(sys.version_info >= (3, 10), sys.executable)`"")) 2>$null
            if ($v -and $v.StartsWith("True")) { return $v.Substring(5).Trim() }
        } catch {}
    }
    $local = Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe" -ErrorAction SilentlyContinue |
             Sort-Object FullName -Descending | Select-Object -First 1
    if ($local) { return $local.FullName }
    return $null
}
$Py = Find-Python
if (-not $Py) {
    Write-Host "Python not found. Installing Python 3.12 for your user account (a few minutes)..."
    winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
    $Py = Find-Python
    if (-not $Py) { throw "Python didn't install. Install it from python.org (tick 'Add python.exe to PATH'), then run install.cmd again." }
}
Write-Host "Using $Py"

Step "Stopping a running copy (if any)"
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" |
    Where-Object { $_.CommandLine -like "*leadengine.desktop*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force }

Step "Copying the program to $App"
New-Item -ItemType Directory -Force -Path $Home_, $App | Out-Null
if (Test-Path "$App\leadengine") { Remove-Item -Recurse -Force "$App\leadengine" }
Copy-Item -Recurse "$Src\leadengine" "$App\leadengine"
Copy-Item "$Src\requirements.txt" "$App\requirements.txt" -Force

Step "Installing what the program needs (first time: a few minutes)"
if (-not (Test-Path "$Venv\Scripts\python.exe")) { & $Py -m venv $Venv }
& "$Venv\Scripts\python.exe" -m pip install --quiet --upgrade pip
& "$Venv\Scripts\python.exe" -m pip install --quiet -r "$App\requirements.txt"
if ($LASTEXITCODE -ne 0) { throw "Installing packages failed. Check the internet connection and run install.cmd again." }

$FirstTime = -not (Test-Path $Settings)
if ($FirstTime) {
    Step "Your settings"
    Copy-Item "$PSScriptRoot\settings.example.env" $Settings
    Write-Host "Notepad is opening settings.env. Fill in at least BACKUP_PASSPHRASE, then save and close Notepad."
    Start-Process notepad.exe $Settings -Wait
}

Push-Location $App
$HasUser = & "$Venv\Scripts\python.exe" -c "from leadengine import db; c = db.connect(); db.init(c); print(c.execute('SELECT COUNT(*) FROM users').fetchone()[0])" 2>$null
Pop-Location
if ($HasUser -eq "0" -or -not $HasUser) {
    Step "Create your login"
    Write-Host "Choose a username and a long password. A QR code opens: scan it with Google Authenticator or Microsoft Authenticator."
    Push-Location $App
    & "$Venv\Scripts\python.exe" -m leadengine.cli create-user
    Pop-Location
}

Step "Starting automatically when you sign in to Windows"
$Pythonw = "$Venv\Scripts\pythonw.exe"
try {
    $action   = New-ScheduledTaskAction -Execute $Pythonw -Argument "-m leadengine.desktop" -WorkingDirectory $App
    $trigger  = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
    $settingsSet = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -StartWhenAvailable -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 5)
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settingsSet `
        -Description "Searches for Seamwise leads in the background." -Force | Out-Null
    Start-ScheduledTask -TaskName $TaskName
    Write-Host "Added to Task Scheduler as '$TaskName'."
} catch {
    Write-Host "Task Scheduler refused ($($_.Exception.Message)); using the Startup folder instead."
    $startup = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Startup\Seamwise Lead Engine.lnk"
    $ws = New-Object -ComObject WScript.Shell
    $lnk = $ws.CreateShortcut($startup); $lnk.TargetPath = $Pythonw; $lnk.Arguments = "-m leadengine.desktop"
    $lnk.WorkingDirectory = $App; $lnk.Save()
    Start-Process $Pythonw -ArgumentList "-m leadengine.desktop" -WorkingDirectory $App -WindowStyle Hidden
}

Step "Desktop shortcut"
$ws = New-Object -ComObject WScript.Shell
$lnk = $ws.CreateShortcut((Join-Path ([Environment]::GetFolderPath("Desktop")) "Seamwise Leads.lnk"))
$edge = @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe", "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe") |
        Where-Object { Test-Path $_ } | Select-Object -First 1
if ($edge) { $lnk.TargetPath = $edge; $lnk.Arguments = "--app=$Url" } else { $lnk.TargetPath = $Url }
$lnk.Save()

Start-Sleep -Seconds 6
Write-Host ""
Write-Host "Done. The engine is running and will start by itself whenever you sign in." -ForegroundColor Green
Write-Host "Dashboard: $Url (or the 'Seamwise Leads' icon on your desktop)."
Write-Host "Settings:  $Settings    Log: $Home_\data\engine.log"
Start-Process $Url
