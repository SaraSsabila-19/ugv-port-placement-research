"""Draw Figure 5 (file F6_energy_band_ports.pdf): Experiments 4 and 5.

usage: python3 make_F6_energy_band_ports.py PATH_TO_W9_STEP07_VERIFIED_RESULTS [out.pdf]
Reads A.json, C.json and step06_metadata/PREDICTION.json; plain matplotlib.
Methods:
1. Experiment 4: seed-level mismatch contrast A (opposed minus aligned, mean of both fleet
   orientations and three scenarios), 16 seeds per point, from A.json.
2. Bars: pointwise two-sided 95% t intervals with the prespecified 0.222 pp SD floor.
3. Shading: calibration-derived bands [L, U] fixed before the confirmatory runs.
4. Experiment 5: D for opposed allocations with P ports minus the aligned six-port reference,
   25% SOC, E0, 32 seeds, from C.json; thin lines are the two fleet orientations.
5. Dashed line: 0.5 pp margin; green shading: certified capacities.
"""
import json, sys
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.lines import Line2D

src = Path(sys.argv[1]); out = sys.argv[2] if len(sys.argv) > 2 else "F6_energy_band_ports.pdf"
A = json.load(open(src / "A.json")); C = json.load(open(src / "C.json"))
PR = json.load(open(src / "step06_metadata/PREDICTION.json"))
plt.rcParams.update({"font.size": 9, "axes.labelsize": 9, "axes.titlesize": 9, "xtick.labelsize": 7,
                     "ytick.labelsize": 7, "legend.fontsize": 7, "legend.frameon": False,
                     "axes.spines.top": False, "axes.spines.right": False, "pdf.fonttype": 42,
                     "savefig.bbox": "tight", "savefig.dpi": 400})
col = {"E0": "#1f5fa8", "ESOGU": "#c8611a"}; mk = {"E0": "o", "ESOGU": "s"}
lab = {"E0": "Nominal, $C_{rr}$ = 0.012", "ESOGU": "Effective, $C_{rr}$ = 0.02823"}
fig, axs = plt.subplots(2, 2, figsize=(5.5, 5.0), gridspec_kw=dict(hspace=0.62, wspace=0.10))
for j, n in enumerate(("UTP", "UM")):
    ax = axs[0, j]
    for m in ("E0", "ESOGU"):
        L, U = PR[n]["bands"][m]; ax.axvspan(L * 100, U * 100, color=col[m], alpha=0.12, lw=0)
        pts = sorted(A["points"][n][m].items(), key=lambda kv: int(kv[0]))
        x = np.array([int(s) / 10 for s, _ in pts]); y = np.array([v["A"]["mean"] for _, v in pts])
        lo = np.array([v["A"]["lower"] for _, v in pts]); hi = np.array([v["A"]["upper"] for _, v in pts])
        ax.errorbar(x, y, yerr=[y - lo, hi - y], fmt=mk[m] + "-", color=col[m], ms=4, lw=1.1, capsize=2, zorder=3)
    ax.axhline(0, color="#6B6B6B", lw=0.6, zorder=1)
    ax.set_title(n, loc="left"); ax.set_xlabel("Initial SOC (%)"); ax.set_xlim(22, 60); ax.set_ylim(-0.4, 4.3)
    ax.set_xticks([25, 35, 45, 55])
    if j == 0: ax.set_ylabel("Mismatch $A$ (pp)")
    else: ax.tick_params(labelleft=False)
h = [Line2D([], [], color=col[m], marker=mk[m], ms=4, lw=1.1, label=lab[m]) for m in ("E0", "ESOGU")]
h += [Patch(color=col[m], alpha=0.25, lw=0, label=f"Band, {'nominal' if m == 'E0' else 'effective'}") for m in ("E0", "ESOGU")]
axs[0, 1].legend(handles=h, loc="upper right", handlelength=1.5, borderaxespad=0.2)
for j, n in enumerate(("UTP", "UM")):
    ax = axs[1, j]; cert = C[n]["certified_capacity"]; P = np.arange(6, 13); cu = C[n]["curves"]
    ax.axvspan(cert - 0.4, 12.4, color="#2a9d5c", alpha=0.10, lw=0)
    for k, ls in ((0, "--"), (1, ":")):
        ax.plot(P, [cu[str(p)]["pointwise_95"][k + 1]["mean"] for p in P], ls, color="#8a8a8a", lw=0.9, zorder=2)
    y = np.array([cu[str(p)]["pointwise_95"][0]["mean"] for p in P])
    lo = np.array([cu[str(p)]["pointwise_95"][0]["lower"] for p in P]); hi = np.array([cu[str(p)]["pointwise_95"][0]["upper"] for p in P])
    ax.errorbar(P, y, yerr=[y - lo, hi - y], fmt="o-", color="#222222", ms=3.5, lw=1.1, capsize=2, zorder=3)
    ax.axhline(0.5, color="#222222", lw=0.8, ls=(0, (4, 2)), zorder=1); ax.axhline(0, color="#6B6B6B", lw=0.6, zorder=1)
    ax.text(6.0, 0.65, "0.5 pp margin", fontsize=7, color="#444444")
    ax.text(cert - 0.3, 1.9, f"certified\n{cert}–12", fontsize=7, color="#1e6e40", va="top")
    ax.set_xticks(P); ax.set_xlim(5.6, 12.6); ax.set_ylim(-0.75, 3.9)
    ax.set_xlabel("Ports, opposed allocation"); ax.set_title(n, loc="left")
    if j == 0: ax.set_ylabel("Difference $D$ from\naligned six ports (pp)")
    else: ax.tick_params(labelleft=False)
hb = [Line2D([], [], color="#222222", marker="o", ms=3.5, lw=1.1, label="Mean, both fleets"),
      Line2D([], [], color="#8a8a8a", ls="--", lw=0.9, label="$F_+$ = (2,4,6)"),
      Line2D([], [], color="#8a8a8a", ls=":", lw=0.9, label="$F_-$ = (6,4,2)")]
axs[1, 1].legend(handles=hb, loc="upper right", handlelength=1.7, borderaxespad=0.2)
for ax, letter in ((axs[0, 0], "a"), (axs[1, 0], "b")):
    ax.text(-0.26, 1.02, letter, transform=ax.transAxes, fontweight="bold", fontsize=10, va="bottom")
fig.savefig(out)
