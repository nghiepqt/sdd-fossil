"""RQ1 figures, drawn from results/numbers.json only (run s00 and s06 first).

- rq1_never_revised_by_role: share of OpenSpec spec files never revised after creation, by lifecycle role
  (s00, numbers.json "headline.openspec_role_never_revised"), with Wilson 95% CIs. SpecMine's role
  change_proposal is labelled "Delta spec", the term of the papers.
- rq1_living_composition: the living specs split by revision type (never revised / merge-only /
  edited; s06) and by placeholder at the snapshot (numbers.json
  "revision_split.type_by_placeholder"). Never revised + placeholder = fossil.
Outputs: results/figures/<name>.pdf (vector, one IEEE column) and .png (preview).
"""
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from common import FIGURES, NUMBERS

COLOR = "#2a78d6"                        # series 1, as in s01; prints as a mid gray
LIGHT = "#c9d9ee"                        # light step of the same hue; prints as a light gray
INK, INK2, GRID, SURFACE = "#0b0b0b", "#52514e", "#e4e3df", "#ffffff"


def style():
    plt.rcParams.update({"font.family": "serif", "font.size": 8, "axes.edgecolor": INK2,
                         "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
                         "pdf.fonttype": 42})


def finish(fig, ax, name):
    ax.xaxis.grid(True, color=GRID, linewidth=0.5, zorder=0)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(axis="y", length=0)
    fig.tight_layout(pad=0.3)
    FIGURES.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGURES / f"{name}.pdf", metadata={"CreationDate": None})
    fig.savefig(FIGURES / f"{name}.png", dpi=200)
    plt.close(fig)


def by_role(nums):
    roles = nums["headline"]["openspec_role_never_revised"]
    rows = [("Living spec\n(specs/)", roles["living"]),
            ("Delta spec\n(changes/<name>/)", roles["change_proposal"]),
            ("Archived spec\n(changes/archive/)", roles["archived"])]
    fig, ax = plt.subplots(figsize=(3.4, 1.35))
    for y, (label, r) in enumerate(rows):
        p = 100 * r["p"]
        ax.barh(y, p, height=0.55, color=COLOR, linewidth=0, zorder=2)
        ax.errorbar(p, y, xerr=[[p - 100 * r["ci_lo"]], [100 * r["ci_hi"] - p]], fmt="none",
                    ecolor=INK, elinewidth=0.6, capsize=1.5, zorder=3)
        ax.text(p + 1.5, y, f"{p:.1f}%", va="center", fontsize=7, color=INK)
        ax.text(1.5, y, f"n = {r['n']:,}", va="center", fontsize=6.5, color=SURFACE, zorder=4)
    ax.set_yticks(range(len(rows)), [r[0] for r in rows], fontsize=7)
    ax.invert_yaxis()
    ax.set_xlim(0, 112)
    ax.set_xticks(range(0, 101, 20))
    ax.spines["bottom"].set_bounds(0, 100)
    ax.set_xlabel("Spec files never revised after creation (%)")
    finish(fig, ax, "rq1_never_revised_by_role")
    return {label.split("\n")[0]: round(100 * r["p"], 1) for label, r in rows}


def living_composition(nums):
    t = nums["revision_split"]["type_by_placeholder"]
    rows = [("Never revised", "none"), ("Merge-only", "merge_only"), ("Edited", "edited")]
    fig, ax = plt.subplots(figsize=(3.4, 1.55))
    out = {}
    for y, (label, key) in enumerate(rows):
        ph, no = 100 * t[key]["placeholder"]["p"], 100 * t[key]["no_placeholder"]["p"]
        ax.barh(y, ph, height=0.55, color=COLOR, edgecolor=SURFACE, linewidth=1, zorder=2)
        ax.barh(y, no, left=ph, height=0.55, color=LIGHT, edgecolor=SURFACE, linewidth=1, zorder=2)
        if key == "none":
            ax.text(ph / 2, y, f"fossils {ph:.1f}", ha="center", va="center", fontsize=6.5, color=SURFACE, zorder=3)
        elif ph >= 6:
            ax.text(ph / 2, y, f"{ph:.1f}", ha="center", va="center", fontsize=6.5, color=SURFACE, zorder=3)
        else:
            ax.text(ph + no + 1, y, f"({ph:.1f} with placeholder)", va="center", fontsize=6.5, color=INK2)
        ax.text(ph + no / 2, y, f"{no:.1f}", ha="center", va="center", fontsize=6.5, color=INK, zorder=3)
        out[key] = {"placeholder": round(ph, 1), "no_placeholder": round(no, 1)}
    ax.set_yticks(range(len(rows)), [r[0] for r in rows], fontsize=7)
    ax.invert_yaxis()
    ax.set_xlim(0, 70)
    ax.set_xlabel(f"Share of the {t['n']:,} living specs (%)")
    handles = [plt.Rectangle((0, 0), 1, 1, color=COLOR), plt.Rectangle((0, 0), 1, 1, color=LIGHT)]
    ax.legend(handles, ["Placeholder at snapshot", "No placeholder"], loc="lower left", bbox_to_anchor=(0, 1.0),
              ncol=2, fontsize=6.5, frameon=False, handlelength=1, handleheight=0.8, borderaxespad=0.1,
              columnspacing=1.2)
    finish(fig, ax, "rq1_living_composition")
    return out


def main():
    nums = json.loads(NUMBERS.read_text())
    style()
    print("never revised by role (%):", by_role(nums))
    print("living composition (% of living):", living_composition(nums))


if __name__ == "__main__":
    main()
