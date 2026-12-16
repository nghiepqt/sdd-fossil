"""Slide versions of figures (presentation, not the report): large fonts, the deck's red and gray.

RQ2: Kaplan-Meier share of living specs edited (other edit) vs revised in any way, by days since creation.
Same data and estimator as s14; only the style differs. Writes results/figures/slides/rq2_km_slide.png.
Other slide charts are drawn in the deck from results/numbers.json.
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from lifelines import KaplanMeierFitter

from common import DERIVED, FIGURES

RED, GRAY, INK, INK2, GRID, BG = "#C8102E", "#8A8F99", "#1B2233", "#4A5263", "#E6E1E0", "#FCF6F5"
X_MAX = 180


def curve(df, col):
    t = df[col].where(df[col].notna(), df.age_days).clip(lower=0).astype(float)
    return KaplanMeierFitter().fit(t, df[col].notna().astype(int))


def main():
    df = pd.read_parquet(DERIVED / "living_features.parquet")
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 20, "axes.edgecolor": INK2,
                         "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2})
    fig, ax = plt.subplots(figsize=(10, 5.8), facecolor=BG)
    ax.set_facecolor(BG)
    for col, color, ls, lw in (("days_to_first_revision", GRAY, (0, (5, 3)), 3.5),
                               ("days_to_first_edit", RED, "-", 5)):
        f = curve(df, col)
        sf = f.survival_function_
        x = sf.index.to_numpy()
        keep = x <= X_MAX
        ax.step(x[keep], 100 * (1 - sf.iloc[keep, 0]), where="post", color=color, linestyle=ls, linewidth=lw)
    ax.set_xlim(0, X_MAX)
    ax.set_ylim(0, 50)
    ax.set_xticks(range(0, X_MAX + 1, 30))
    ax.set_yticks(range(0, 51, 10), [f"{v}%" for v in range(0, 51, 10)])
    ax.set_xlabel("Days since the living spec was created", labelpad=10)
    ax.yaxis.grid(True, color=GRID, linewidth=1)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(length=0, pad=8)
    fig.tight_layout(pad=0.4)
    out = FIGURES / "slides"
    out.mkdir(parents=True, exist_ok=True)
    fig.savefig(out / "rq2_km_slide.png", dpi=160, facecolor=BG)


if __name__ == "__main__":
    main()
