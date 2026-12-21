"""Is the owner home? Their phone on the home Wi-Fi = home ("present"), otherwise "away".

Checked from this machine every 30 s, no setup on the phone beyond Tailscale (already installed):
  1. `tailscale ping` the phone. When both are on the home network, Tailscale talks to it
     directly over the LAN ("via 192.168.x.y"), which also tells us the phone's local address.
  2. Ping that local address (and knock on TCP 62078, which wakes a dozing iPhone), then check
     the neighbour table for the phone's Wi-Fi hardware address learned earlier. This keeps
     working when the phone's Tailscale is idle.
  The phone's Wi-Fi address can also be given once (`lulu presence setup <address>`, from
  iPhone Settings > Wi-Fi > (i) > Private Wi-Fi Address); then Tailscale isn't needed at all.
  If the phone's local IP is unknown or changed, the network is swept at most every 5 minutes.
  away: no sign of the phone on the home network for 5 minutes (a locked phone dozes on Wi-Fi).

This says home vs. out, not which room. Presence stays on this machine: nothing is logged or sent.
"""
from __future__ import annotations

import ipaddress
import json
import re
import socket
import subprocess
import threading
import time

from .config import DATA

CONFIG = DATA / "presence.json"
CHECK_EVERY = 30      # s between checks
AWAY_AFTER = 300      # s without any sign of the phone before switching to away
SWEEP_EVERY = 300     # s between network sweeps while the phone's IP is unknown
_last_sweep = 0.0


def load_config() -> dict:
    return json.loads(CONFIG.read_text()) if CONFIG.exists() else {}


def save_config(cfg: dict) -> None:
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(cfg, indent=2))


def _run(*cmd: str, timeout: float = 10) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def lan_networks() -> list[ipaddress.IPv4Network]:
    """This machine's local IPv4 networks (e.g. 192.168.1.0/24), Tailscale excluded."""
    nets = []
    for line in _run("ip", "-4", "-o", "addr", "show").splitlines():
        m = re.search(r"^\d+:\s+(\S+)\s+inet\s+(\S+)", line)
        if m and m.group(1) not in ("lo", "tailscale0"):
            net = ipaddress.ip_interface(m.group(2)).network
            if net.is_private:
                nets.append(net)
    return nets


def _on_lan(ip: str, nets) -> bool:
    try:
        return any(ipaddress.ip_address(ip) in n for n in nets)
    except ValueError:
        return False


def tailscale_path(peer: str) -> str | None:
    """Local IP the phone answers Tailscale from if it's on this LAN; None if relayed/offline."""
    out = _run("tailscale", "ping", "--c", "2", "--timeout", "4s", peer, timeout=15)
    nets = lan_networks()
    for ip in re.findall(r"via \[?([0-9.]+)\]?:\d+", out):
        if _on_lan(ip, nets):
            return ip
    return None


def neighbours() -> dict[str, tuple[str, str]]:
    """{mac: (ip, state)} from the kernel's neighbour table."""
    out = {}
    for line in _run("ip", "-4", "neigh", "show").splitlines():
        m = re.match(r"(\S+) dev \S+ lladdr (\S+) (\S+)", line)
        if m:
            out[m.group(2).lower()] = (m.group(1), m.group(3))
    return out


def knock(ip: str) -> bool:
    """Ping once and try TCP 62078 (iPhone sync service; wakes a dozing iPhone). True if it answered."""
    try:
        with socket.create_connection((ip, 62078), timeout=1.5):
            return True
    except ConnectionRefusedError:
        return True          # a refusal still means the phone is there
    except OSError:
        pass
    return subprocess.run(["ping", "-c", "1", "-W", "1", ip], capture_output=True).returncode == 0


def sweep() -> None:
    """Ping every address on the local networks once (fills the neighbour table). Rate-limited."""
    global _last_sweep
    if time.time() - _last_sweep < SWEEP_EVERY:
        return
    _last_sweep = time.time()
    procs = []
    for net in lan_networks():
        if net.num_addresses > 1024:            # don't sweep big networks
            continue
        for host in net.hosts():
            procs.append(subprocess.Popen(["ping", "-c", "1", "-W", "1", str(host)],
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    for pr in procs:
        pr.wait()


def normalize_mac(mac: str) -> str | None:
    m = re.sub(r"[^0-9a-fA-F]", "", mac or "")
    return ":".join(m[i:i + 2] for i in range(0, 12, 2)).lower() if len(m) == 12 else None


def check(cfg: dict) -> tuple[bool, str, dict]:
    """One check. Returns (home, how, learned) where learned may hold a new phone_ip / phone_mac."""
    learned: dict = {}
    mac = (cfg.get("phone_mac") or "").lower()
    ip = cfg.get("phone_ip")
    if mac:                                   # its IP may have changed (DHCP)
        n = neighbours()
        if mac not in n:
            sweep()
            n = neighbours()
        ip = n.get(mac, (ip, ""))[0] or ip
    if ip and _on_lan(ip, lan_networks()) and knock(ip):
        n = neighbours()
        if not mac or n.get(mac, ("", ""))[0] == ip:
            if not mac:                       # learn the Wi-Fi hardware address once the IP is confirmed
                for m, (nip, _) in n.items():
                    if nip == ip:
                        learned["phone_mac"] = m
            learned["phone_ip"] = ip
            return True, "wifi", learned
    peer = cfg.get("tailscale")
    if peer:
        lan_ip = tailscale_path(peer)
        if lan_ip:
            learned["phone_ip"] = lan_ip
            if lan_ip != cfg.get("phone_ip"):
                learned["phone_mac"] = None   # relearn the hardware address for the new IP
            knock(lan_ip)
            for m, (nip, _) in neighbours().items():
                if nip == lan_ip:
                    learned["phone_mac"] = m
            return True, "tailscale", learned
    return False, "", learned


class Presence:
    """Background watcher started by the server. state() is safe to call from any thread."""

    def __init__(self):
        self.cfg = load_config()
        self.current = "unknown"
        self.started = self.since = time.time()
        self.last_home = 0.0
        self.how = None
        self.error = None
        self.listeners = []                             # fn(old, new)
        self.stop = threading.Event()

    def enabled(self) -> bool:
        return bool(self.cfg.get("tailscale") or self.cfg.get("phone_ip") or self.cfg.get("phone_mac")) and self.cfg.get("enabled", True)

    def start(self) -> None:
        if self.enabled():
            threading.Thread(target=self._run, daemon=True, name="presence").start()

    def _run(self):
        while not self.stop.is_set():
            try:
                self.error = None
                self._tick()
            except Exception as e:
                self.error = str(e)[:200]
            self.stop.wait(CHECK_EVERY)

    def _tick(self):
        home, how, learned = check(self.cfg)
        if learned:
            self.cfg.update({k: v for k, v in learned.items()})
            save_config({k: v for k, v in self.cfg.items() if v is not None})
        now = time.time()
        if home:
            self.last_home, self.how = now, how
            new = "present"
        elif self.current == "present" and now - self.last_home < AWAY_AFTER:
            new = "present"
        elif self.current == "unknown" and now - self.started < AWAY_AFTER:
            new = "unknown"                             # just started: wait for evidence
        else:
            new = "away"
        if new != self.current:
            old, self.current, self.since = self.current, new, now
            for fn in self.listeners:
                try:
                    fn(old, new)
                except Exception:
                    pass

    def state(self) -> dict:
        if not self.enabled():
            return {"state": "off"}
        return {"state": self.current, "since": int(self.since), "where": "home" if self.current == "present" else None,
                "via": self.how if self.current == "present" else None,
                "last_seen": int(self.last_home) or None, "error": self.error}


# ---------------------------------------------------------------- CLI: lulu presence ...
def _phones() -> list[tuple[str, str, bool]]:
    """Tailscale peers that are phones: (MagicDNS short name, OS, online)."""
    try:
        d = json.loads(_run("tailscale", "status", "--json"))
    except ValueError:
        return []
    out = []
    for p in (d.get("Peer") or {}).values():
        if p.get("OS") in ("iOS", "android"):
            out.append(((p.get("DNSName") or "").split(".")[0], p["OS"], bool(p.get("Online"))))
    return out


def cli_setup(args: list[str]) -> None:
    if args:                                  # lulu presence setup <phone Wi-Fi address>
        mac = normalize_mac(args[0])
        if not mac:
            print("That doesn't look like a Wi-Fi address (it looks like 12:34:56:78:9a:bc).")
            return
        cfg = load_config()
        cfg.update({"method": "wifi", "phone_mac": mac, "enabled": True})
        cfg.pop("phone_ip", None)
        save_config(cfg)
        print(f"Saved Wi-Fi address {mac}. Looking for it on the network...")
        global _last_sweep
        _last_sweep = 0.0
        home, how, learned = check(cfg)
        cfg.update({k: v for k, v in learned.items() if v is not None})
        save_config(cfg)
        print(f"Found it ({cfg.get('phone_ip')}). Restart Lulu: sudo systemctl restart lulu" if home else
              "Not found on the network right now. Is the phone on the home Wi-Fi? Then: lulu presence watch")
        return
    phones = _phones()
    if not phones:
        print("No phone found on your Tailscale network. Install Tailscale on the phone and sign in.")
        return
    for i, (name, os_, online) in enumerate(phones, 1):
        print(f"  {i}. {name} ({os_}, {'online' if online else 'offline'})")
    pick = "1" if len(phones) == 1 else input("Which one is your phone? Number: ").strip()
    try:
        name = phones[int(pick) - 1][0]
    except (ValueError, IndexError):
        print("Not a valid number.")
        return
    cfg = {"method": "wifi", "tailscale": name, "enabled": True}
    save_config(cfg)
    print(f"Saved {name}. Checking now (keep the phone on your home Wi-Fi)...")
    home, how, learned = check(cfg)
    cfg.update({k: v for k, v in learned.items() if v is not None})
    save_config(cfg)
    if home:
        print(f"Found it on the home network ({cfg.get('phone_ip')}). Restart Lulu: sudo systemctl restart lulu")
    else:
        print("Not on the home network right now. Join the phone to your home Wi-Fi (Wi-Fi on, not just mobile data),")
        print("open Tailscale on it once, then run: lulu presence watch")


def cli_watch() -> None:
    cfg = load_config()
    print(f"Checking {cfg.get('tailscale', cfg.get('phone_ip'))} every {CHECK_EVERY} s. Ctrl-C to stop.")
    try:
        while True:
            home, how, learned = check(cfg)
            if learned:
                cfg.update(learned)
                save_config({k: v for k, v in cfg.items() if v is not None})
            print(f"  {time.strftime('%H:%M:%S')}  " +
                  (f"home (via {how}, {cfg.get('phone_ip')})" if home else "not on the home network"), flush=True)
            time.sleep(CHECK_EVERY)
    except KeyboardInterrupt:
        pass


def cli(rest: list[str]) -> None:
    sub = rest[0] if rest else "status"
    if sub == "setup":
        cli_setup(rest[1:])
    elif sub == "watch":
        cli_watch()
    elif sub in ("on", "off"):
        cfg = load_config()
        cfg["enabled"] = sub == "on"
        save_config(cfg)
        print(f"Presence {sub}. Restart Lulu: sudo systemctl restart lulu")
    elif sub == "status":
        cfg = load_config()
        print(json.dumps(cfg, indent=2) if cfg else "Not set up. Run: lulu presence setup")
    else:
        print("lulu presence setup [phone Wi-Fi address] | watch | status | on | off")
# Cups_Y1106
