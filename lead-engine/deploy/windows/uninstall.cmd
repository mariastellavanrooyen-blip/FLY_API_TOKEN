@echo off
rem Stops the engine and removes the auto-start. Your leads, settings and backups are kept in
rem %LOCALAPPDATA%\SeamwiseLeads; delete that folder yourself only if you want them gone.
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe'\" | Where-Object { $_.CommandLine -like '*leadengine.desktop*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }; Unregister-ScheduledTask -TaskName 'Seamwise Lead Engine' -Confirm:$false -ErrorAction SilentlyContinue; Remove-Item \"$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup\Seamwise Lead Engine.lnk\" -ErrorAction SilentlyContinue"
echo Seamwise Lead Engine stopped and removed from start-up. Your data is still in %LOCALAPPDATA%\SeamwiseLeads.
pause
