"""Milestone 1 check: is there a visible difference between present / moving / away?

  python -m ml.presence.plot            # latest session of each label
Writes data/csi/plots/heatmaps-<time>.png (git-ignored) and prints a simple variation score.
"""
from __future__ import annotations

import datetime as dt

import numpy as np

from .common import CSI_DIR, LABELS, load_sessions


def main() -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    latest = {}
    for s in load_sessions():
        latest[s["label"]] = s                      # sorted by day/time, so the last one wins
    if not latest:
        print("No sessions yet. Record some with: python -m ml.presence.collect --label away --minutes 3")
        return
    labels = [l for l in LABELS if l in latest]
    fig, axes = plt.subplots(2, len(labels), figsize=(6 * len(labels), 8), squeeze=False)
    for i, lab in enumerate(labels):
        s = latest[lab]
        amp = s["amp"][: 30 * 100].astype(np.float32)   # first ~30 s
        t = (s["t_ms"][: len(amp)] - s["t_ms"][0]) / 1000
        ax = axes[0][i]
        ax.imshow(amp.T, aspect="auto", origin="lower", extent=[t[0], t[-1], 0, amp.shape[1]], cmap="viridis")
        ax.set_title(f"{lab}: {s['path'].parent.name}/{s['path'].stem}")
        ax.set_xlabel("seconds"); ax.set_ylabel("subcarrier")
        sd = s["amp"].astype(np.float32).std(axis=0)
        axes[1][i].bar(range(len(sd)), sd)
        axes[1][i].set_title("variation over time per subcarrier (std)")
        print(f"{lab:8s} frames={len(s['amp']):6d}  mean amp={s['amp'].mean():6.1f}  "
              f"variation={sd.mean():5.2f}  RSSI={s['rssi'].mean():.0f} dBm")
    out = CSI_DIR / "plots" / f"heatmaps-{dt.datetime.now():%Y%m%d-%H%M%S}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out, dpi=110)
    print("Saved", out)
    print("Expect 'moving' >> 'present' > 'away' in variation if the sensor can see you.")


if __name__ == "__main__":
    main()
# Cups_Y1106
