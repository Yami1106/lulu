# Creates "Lulu" shortcuts on the Desktop and in the Start menu, with Lulu's moon icon.
$root = Split-Path $PSScriptRoot -Parent
$py = Join-Path $env:USERPROFILE '.venvs\lulu\Scripts\pythonw.exe'
$icon = Join-Path $root 'assets\lulu.ico'
$places = @(
  (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Lulu.lnk'),
  (Join-Path ([Environment]::GetFolderPath('Programs')) 'Lulu.lnk')
)
$shell = New-Object -ComObject WScript.Shell
foreach ($lnk in $places) {
  $s = $shell.CreateShortcut($lnk)
  $s.TargetPath = $py
  $s.Arguments = '-m lulu.server'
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
