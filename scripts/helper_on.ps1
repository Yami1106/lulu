# Turns this laptop's graphics card into a helper for Lulu's server, for a set time, then off again.
# Started by hand only: no service, no scheduled task, nothing at login. Keep the window open.
#
#   powershell -File scripts\helper_on.ps1                  on for 2 hours
#   powershell -File scripts\helper_on.ps1 -Hours 1         on for 1 hour (6 at most)
#   powershell -File scripts\helper_off.ps1                 off now (or press Ctrl+C, or close the window)
#
# Once, before the first time (asks for the administrator's yes, for two firewall rules):
#   powershell -File scripts\helper_on.ps1 -Setup -Server <server's Tailscale name> -Models <folder with the model>
#
# It listens only on this laptop's Tailscale address, and the firewall lets only the server in. Tailscale's own
# rule ("Tailscale-In") lets every device of the owner in, so an allow rule isn't enough: one rule blocks the rest.
# The server's address and the folder are kept in data\helper.json, never in git.
param(
  [ValidateRange(0.005, 6)][double]$Hours = 2,
  [switch]$Setup,
  [string]$Server,
  [string]$Models
)
$ErrorActionPreference = 'Stop'
$Port = 11434
$Data = Join-Path (Split-Path $PSScriptRoot) 'data'
$ConfigFile = Join-Path $Data 'helper.json'
$PidFile = Join-Path $Data 'helper.pid'
$AllowRule = 'LuluHelper-Allow'
$BlockRule = 'LuluHelper-Block'

function Stop-WithMessage([string]$Text) { Write-Host $Text -ForegroundColor Yellow; exit 1 }

function Get-TailscaleExe {
  $c = Get-Command tailscale -ErrorAction SilentlyContinue
  if ($c) { return $c.Source }
  $p = Join-Path $env:ProgramFiles 'Tailscale\tailscale.exe'
  if (Test-Path $p) { return $p }
  Stop-WithMessage 'Tailscale is not installed.'
}

function Get-OllamaExe {
  $p = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
  if (Test-Path $p) { return $p }
  $c = Get-Command ollama -ErrorAction SilentlyContinue
  if ($c) { return $c.Source }
  Stop-WithMessage 'Ollama is not installed.'
}

# Every IPv4 address except one, as the two ranges the firewall understands
function Get-OtherAddresses([string]$Ip) {
  $b = ([Net.IPAddress]$Ip).GetAddressBytes(); [Array]::Reverse($b)
  $n = [BitConverter]::ToUInt32($b, 0)
  $show = { param([uint32]$v) $x = [BitConverter]::GetBytes($v); [Array]::Reverse($x); ([Net.IPAddress]$x).ToString() }
  return @("0.0.0.1-$(& $show ($n - 1))", "$(& $show ($n + 1))-255.255.255.255")
}

# Both rules there, switched on, and about this server and this laptop?
function Test-Rules([string]$ServerIp, [string]$MyIp) {
  foreach ($want in @(@($AllowRule, 'Allow', @($ServerIp)), @($BlockRule, 'Block', @(Get-OtherAddresses $ServerIp)))) {
    $r = Get-NetFirewallRule -Name $want[0] -ErrorAction SilentlyContinue
    if (-not $r -or $r.Enabled -ne 'True' -or $r.Action -ne $want[1] -or $r.Direction -ne 'Inbound' -or $r.Profile -ne 'Any') { return $false }
    $a = $r | Get-NetFirewallAddressFilter; $p = $r | Get-NetFirewallPortFilter
    if ((@($a.RemoteAddress) | Sort-Object) -join ',' -ne (($want[2] | Sort-Object) -join ',')) { return $false }
    if ("$($a.LocalAddress)" -ne $MyIp -or "$($p.LocalPort)" -ne "$Port" -or $p.Protocol -ne 'TCP') { return $false }
  }
  return $true
}

$ts = Get-TailscaleExe
$MyIp = (& $ts ip -4 | Select-Object -First 1)
if ($MyIp -notmatch '^100\.\d+\.\d+\.\d+$') { Stop-WithMessage 'Tailscale is not connected: open it and sign in first.' }

if ($Setup) {
  if (-not $Server -or -not $Models) { Stop-WithMessage 'Setup needs -Server <Tailscale name> and -Models <folder>.' }
  if (-not (Test-Path (Join-Path $Models 'manifests'))) { Stop-WithMessage "No Ollama models in $Models." }
  $ServerIp = (& $ts ip -4 $Server | Select-Object -First 1)
  if ($ServerIp -notmatch '^100\.\d+\.\d+\.\d+$' -or $ServerIp -eq $MyIp) { Stop-WithMessage "Tailscale doesn't know another device called $Server." }
  New-Item -ItemType Directory -Force $Data | Out-Null
  @{ server = $ServerIp; models = (Resolve-Path $Models).Path } | ConvertTo-Json | Out-File $ConfigFile -Encoding ascii
  if (-not (Test-Rules $ServerIp $MyIp)) {
    $others = (Get-OtherAddresses $ServerIp | ForEach-Object { "'$_'" }) -join ','
    $admin = @"
`$ErrorActionPreference = 'Stop'
Remove-NetFirewallRule -Name '$BlockRule','$AllowRule' -ErrorAction SilentlyContinue
New-NetFirewallRule -Name '$BlockRule' -DisplayName 'Lulu helper: block everyone but the server' -Direction Inbound -Action Block -Protocol TCP -LocalPort $Port -LocalAddress $MyIp -RemoteAddress $others -Profile Any | Out-Null
New-NetFirewallRule -Name '$AllowRule' -DisplayName 'Lulu helper: allow the server' -Direction Inbound -Action Allow -Protocol TCP -LocalPort $Port -LocalAddress $MyIp -RemoteAddress $ServerIp -Profile Any | Out-Null
"@
    Write-Host 'Windows will ask for permission to add two firewall rules (only the server may reach the helper).'
    $code = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($admin))
    try { Start-Process powershell -Verb RunAs -Wait -WindowStyle Hidden -ArgumentList '-NoProfile', '-EncodedCommand', $code }
    catch { Stop-WithMessage 'Permission was not given, so nothing was set up. Run the setup again when ready.' }
    if (-not (Test-Rules $ServerIp $MyIp)) { Stop-WithMessage "The firewall rules aren't right, so the helper stays off." }
  }
  Write-Host 'Set up. Turn the helper on with: powershell -File scripts\helper_on.ps1'
  exit 0
}

if (-not (Test-Path $ConfigFile)) { Stop-WithMessage 'Not set up yet: see the top of this file (-Setup).' }
$cfg = Get-Content $ConfigFile -Raw | ConvertFrom-Json
if (-not (Test-Rules $cfg.server $MyIp)) { Stop-WithMessage 'The firewall rules are missing or changed, so the helper stays off. Run -Setup again.' }
if (-not (Test-Path (Join-Path $cfg.models 'manifests'))) { Stop-WithMessage "The model's folder isn't there: $($cfg.models)" }
if (Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue | Where-Object { $_.LocalAddress -in $MyIp, '0.0.0.0', '::' }) {
  Stop-WithMessage "Something already listens there: the helper is on, or Ollama's app is set to be reachable from the network."
}

# These settings are for this one program, not for all of Windows
$set = @{ OLLAMA_HOST = "${MyIp}:$Port"; OLLAMA_MODELS = $cfg.models; OLLAMA_KEEP_ALIVE = '5m'; OLLAMA_MAX_LOADED_MODELS = '1'; OLLAMA_NUM_PARALLEL = '1'; OLLAMA_CONTEXT_LENGTH = '4096' }
$old = @{}
foreach ($k in $set.Keys) { $old[$k] = [Environment]::GetEnvironmentVariable($k); [Environment]::SetEnvironmentVariable($k, $set[$k]) }
$proc = $null
try {
  $proc = Start-Process (Get-OllamaExe) -ArgumentList 'serve' -NoNewWindow -PassThru -RedirectStandardOutput (Join-Path $Data 'helper.out.log') -RedirectStandardError (Join-Path $Data 'helper.log')
  $null = $proc.Handle
  "$($proc.Id) $($proc.StartTime.Ticks)" | Out-File $PidFile -Encoding ascii
  $end = (Get-Date).AddHours($Hours)                      # by the clock: time asleep counts too
  $up = $false
  while (-not $up -and -not $proc.HasExited -and (Get-Date) -lt $end) {
    Start-Sleep -Milliseconds 500
    $up = [bool](Get-NetTCPConnection -State Listen -LocalPort $Port -LocalAddress $MyIp -ErrorAction SilentlyContinue)
  }
  if ($up) { Write-Host "Lulu's helper is on until $($end.ToString('HH:mm')). Close this window or press Ctrl+C to turn it off sooner." }
  while (-not $proc.HasExited -and (Get-Date) -lt $end) { Start-Sleep -Seconds 2 }
}
finally {
  if ($proc -and -not $proc.HasExited) { & taskkill.exe /PID $proc.Id /T /F | Out-Null }
  foreach ($k in $old.Keys) { [Environment]::SetEnvironmentVariable($k, $old[$k]) }
  Remove-Item $PidFile -ErrorAction SilentlyContinue
  Write-Host "Lulu's helper is off."
}
# Cups_Y1106
