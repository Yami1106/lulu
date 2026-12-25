# Turns Lulu's helper off now (see helper_on.ps1). Touches only the program helper_on.ps1 started.
#   powershell -File scripts\helper_off.ps1
$PidFile = Join-Path (Split-Path $PSScriptRoot) 'data\helper.pid'
$id, $started = if (Test-Path $PidFile) { (Get-Content $PidFile -Raw).Trim() -split ' ' }
$p = if ($id) { Get-Process -Id $id -ErrorAction SilentlyContinue }
if ($p -and $p.ProcessName -eq 'ollama' -and "$($p.StartTime.Ticks)" -eq $started) {
  & taskkill.exe /PID $id /T /F | Out-Null
  Write-Host "Lulu's helper is off."
} else {
  Write-Host "Lulu's helper wasn't on."
}
Remove-Item $PidFile -ErrorAction SilentlyContinue
# Cups_Y1106
