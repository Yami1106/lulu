# Creates "Lulu" shortcuts on the Desktop and in the Start menu, with Lulu's moon icon.
#   install_shortcuts.ps1 -ServerUrl https://<server>.<tailnet>.ts.net   opens the always-on server's Lulu
#   install_shortcuts.ps1                                                runs a separate Lulu on this PC
param([string]$ServerUrl = '')

$root = Split-Path $PSScriptRoot -Parent
$icon = Join-Path $root 'assets\lulu.ico'
if ($ServerUrl) {
  if ($ServerUrl -notmatch '^https://[\w.-]+\.ts\.net/?$') { Write-Host "Expected https://<server>.<tailnet>.ts.net"; exit 1 }
  $target = @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
              "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
  if (-not $target) { Write-Host 'Microsoft Edge was not found.'; exit 1 }
  $arguments = "--app=$($ServerUrl.TrimEnd('/'))/ --window-size=1280,860"
} else {
  $target = Join-Path $env:USERPROFILE '.venvs\lulu\Scripts\pythonw.exe'
  $arguments = '-m lulu.server'
}
$places = @(
  (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Lulu.lnk'),
  (Join-Path ([Environment]::GetFolderPath('Programs')) 'Lulu.lnk')
)
$shell = New-Object -ComObject WScript.Shell
foreach ($lnk in $places) {
  $s = $shell.CreateShortcut($lnk)
  $s.TargetPath = $target
  $s.Arguments = $arguments
  $s.WorkingDirectory = $root
  $s.IconLocation = "$icon,0"
  $s.Description = 'Lulu - your career and research agent'
  $s.Save()
  Write-Host "Created $lnk"
}
# Refresh icons so the new one shows right away.
& ie4uinit.exe -show
Write-Host "Done. Search 'Lulu' in the Start menu, or double-click Lulu on your desktop."
# Cups_Y1106
