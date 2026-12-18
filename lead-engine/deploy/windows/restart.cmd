@echo off
rem Restart the engine after changing settings.env.
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe'\" | Where-Object { $_.CommandLine -like '*leadengine.desktop*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }; Start-Sleep 2; Start-ScheduledTask -TaskName 'Seamwise Lead Engine' -ErrorAction SilentlyContinue"
echo Restarted. Open http://localhost:8000 in a minute.
pause
