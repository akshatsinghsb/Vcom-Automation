# Creates a Windows Task Scheduler job that runs vcom_daily.py every day at 10:00 AM
# Run once from PowerShell (no Administrator required):
#   .\schedule_task.ps1

$TaskName   = "VCOM Daily Orders Report"
$ScriptPath = "C:\Users\Akshat Singh\Documents\Vcom Automation\vcom_daily.py"
$PythonExe  = (Get-Command python).Source
$WorkDir    = "C:\Users\Akshat Singh\Documents\Vcom Automation"

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "Removed old task." -ForegroundColor Yellow
}

$action   = New-ScheduledTaskAction -Execute $PythonExe -Argument "`"$ScriptPath`"" -WorkingDirectory $WorkDir
$trigger  = New-ScheduledTaskTrigger -Daily -At "10:00AM"
$settings = New-ScheduledTaskSettingsSet `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 30) `
    -RestartCount 2 `
    -RestartInterval (New-TimeSpan -Minutes 5) `
    -StartWhenAvailable

$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

Register-ScheduledTask `
    -TaskName    $TaskName `
    -Action      $action `
    -Trigger     $trigger `
    -Settings    $settings `
    -Principal   $principal `
    -Description "Fetches GoKwik orders report from Gmail, extracts VCOM orders, appends to monthly sheets."

Write-Host ""
Write-Host "Task '$TaskName' scheduled at 10:00 AM daily." -ForegroundColor Green
Write-Host ""
Write-Host "Useful commands:"
Write-Host "  Run now:    Start-ScheduledTask -TaskName '$TaskName'"
Write-Host "  Check log:  Get-Content '$WorkDir\run_log.txt' -Tail 30"
Write-Host "  Remove:     Unregister-ScheduledTask -TaskName '$TaskName' -Confirm:`$false"
