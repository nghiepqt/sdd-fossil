"""After bash src/run_msr_v2.sh, run from the replication root with PYTHONPATH=src."""
import os
os.environ["SPECMINE_MSR_V2"] = "1"
from s14_rq2_maintenance import DERIVED, X_MAX, BASE, COLOR, GRID, INK, INK2, event_cols, km, plt, pd
from common import ROOT

FIGURES = ROOT / "results" / "msr_v2" / "figures"


import numpy as np
from scipy.sparse import csr_matrix


def bands(df, col, fit):
    """Resample whole repositories jointly using the same seed for each curve."""
    repo, names = pd.factorize(df.repo_name, sort=True)
    t, event = event_cols(df, col)
    n = len(names)
    days = X_MAX + 2
    # Keep later observations at risk throughout the displayed interval.
    idx = (t.clip(upper=days-1).astype(int).to_numpy(), repo)
    exits = csr_matrix((np.ones(len(t)), idx), shape=(days,n))
    events = csr_matrix((event.to_numpy(), idx), shape=(days,n))
    def curve(weights):
        risk = (exits @ weights)[::-1].cumsum(axis=0)[::-1][:-1]
        return 100*(1-(1-(events @ weights)[:-1]/risk).cumprod(axis=0))
    np.testing.assert_allclose(curve(np.ones(n)), 100*(1-fit.predict(range(days-1)).values), atol=1e-8)
    rng = np.random.default_rng(20261222)
    draws = np.stack([curve(np.bincount(rng.integers(n,size=n), minlength=n)) for _ in range(2000)])
    low, high = np.percentile(draws, [2.5,97.5], axis=0)
    old = fit.confidence_interval_survival_function_.loc[:X_MAX].iloc[-1]
    print(col, low[-1], high[-1], 'width ratio', (high[-1]-low[-1])/(100*(old.iloc[1]-old.iloc[0])))
    return low, high


def main():
    df = pd.read_parquet(DERIVED / "living_features.parquet",
                         columns=["repo_name", "age_days", "days_to_first_revision", "days_to_first_edit"])
    f_rev, rev = km(*event_cols(df, "days_to_first_revision"), "First revision (any type)")
    f_edit, edit = km(*event_cols(df, "days_to_first_edit"), "First other edit")
    plt.rcParams.update({"font.family": "serif", "font.size": 8, "axes.edgecolor": INK2,
                         "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2, "pdf.fonttype": 42})
    fig, ax = plt.subplots(figsize=(3.4, 2.05))
    for f, color, ls, label in ((f_rev, BASE, (0, (4, 2)), f_rev.label),
                                (f_edit, COLOR, "-", f_edit.label)):
        sf = f.survival_function_
        col = "days_to_first_revision" if f is f_rev else "days_to_first_edit"
        low, high = bands(df, col, f)
        x = sf.index.to_numpy()
        keep = x <= X_MAX
        ax.fill_between(range(X_MAX+1), low, high, step="post",
                        color=color, alpha=0.22, linewidth=0, zorder=1)
        ax.step(x[keep], 100 * (1 - sf.iloc[keep, 0]), where="post", color=color, linestyle=ls, linewidth=1.4,
                zorder=2)
        y_end = 100 * (1 - float(f.survival_function_at_times(X_MAX).iloc[0]))
        ax.text(X_MAX * 0.98, y_end + 3.2, f"{label}: {y_end:.1f}%", ha="right", va="bottom", fontsize=7, color=INK)
    ax.set_xlim(0, X_MAX)
    ax.set_ylim(0, 52)
    ax.set_xticks(range(0, X_MAX + 1, 30))
    ax.set_xlabel("Days since the living spec was created")
    ax.set_ylabel("Living specs revised (%)")
    ax.yaxis.grid(True, color=GRID, linewidth=0.5, zorder=0)
    ax.spines[["top", "right"]].set_visible(False)
    for fit, stats in [(f_rev, rev), (f_edit, edit)]:
        print(fit.label, stats[f"d{X_MAX}"])
    fig.tight_layout(pad=0.3)
    FIGURES.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGURES / "rq2_time_to_first_edit_msr.pdf", metadata={"CreationDate": None})
    plt.close(fig)


if __name__ == "__main__":
    main()
