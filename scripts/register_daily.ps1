# Registers a Windows scheduled task that runs `lulu daily` every morning at 8:00.
# The daily run only reads and searches (grades, GitHub, jobs, research, phone export);
# it never applies anywhere or edits your resume.
# Run this yourself when you want the schedule:  powershell -File scripts\register_daily.ps1
$root = Split-Path $PSScriptRoot -Parent
$action = New-ScheduledTaskAction -Execute "cmd.exe" `
  -Argument "/c `"$root\lulu.cmd`" daily >> `"$root\data\daily.log`" 2>&1" -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -Daily -At 8:00am
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -RunOnlyIfNetworkAvailable
Register-ScheduledTask -TaskName "Lulu daily" -Action $action -Trigger $trigger -Settings $settings `
  -Description "Lulu: refresh grades, GitHub, job radar, research digest, iPhone export" -Force
Write-Host "Registered 'Lulu daily' (8:00 AM). Remove with: Unregister-ScheduledTask -TaskName 'Lulu daily'"
# Cups_Y1106
