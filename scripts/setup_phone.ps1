# Gives your iPhone a private HTTPS link to Lulu through Tailscale.
# Before running: install Tailscale on this PC and your iPhone, sign in to the same account on both,
# and in the Tailscale admin console (DNS page) turn on MagicDNS and HTTPS Certificates.
$ts = 'C:\Program Files\Tailscale\tailscale.exe'
if (-not (Test-Path $ts)) { Write-Host 'Tailscale is not installed on this PC yet: https://tailscale.com/download/windows'; exit 1 }

$status = & $ts status --json | ConvertFrom-Json
if ($status.BackendState -ne 'Running') { Write-Host 'Tailscale is installed but not signed in. Open Tailscale from the tray and sign in, then run this again.'; exit 1 }
$name = $status.Self.DNSName.TrimEnd('.')

# Share Lulu (127.0.0.1:8765) to your own tailnet only, over HTTPS. Not "funnel": nothing is public.
& $ts serve --bg --https=443 http://127.0.0.1:8765
if ($LASTEXITCODE -ne 0) {
  Write-Host "Couldn't set up HTTPS. In the Tailscale admin console, open DNS and enable MagicDNS and HTTPS Certificates, then run this again."
  exit 1
}
Write-Host ""
Write-Host "Done. Your phone link: https://$name/"
Write-Host "Open Lulu on this PC -> Settings -> iPhone -> 'Show pairing QR code', and scan it with your iPhone."
Write-Host "To turn the phone link off later:  tailscale serve --https=443 off"
# Cups_Y1106
