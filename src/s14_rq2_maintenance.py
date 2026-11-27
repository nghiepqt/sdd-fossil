"""RQ2: what characterizes maintained living specs? Time to the first edit and who edits.

Input: data/derived/living_features.parquet (s13). Definitions are those of s13 and README.md.

- Time to first other edit (main event): days from the creation commit to the first revision that is not an
  archive merge, Kaplan-Meier over all living specs, censored at the snapshot for specs without one. Reported as
  the cumulative share edited by HORIZONS days (1 - S(t), 95% CI from lifelines' exponential Greenwood bounds)
  and the number of specs still at risk.
- Baseline: the same with any revision (archive merges included) as the event.
- Strata (fixed at creation, so not affected by later edits): creator (human / agent), bulk class and whether
  the spec was created by an archive commit.
- Who edits: actor shares over all other edits, the actor of the first other edit, and creator x first editor.
- A negative time (author date of a revision before that of the creation commit; rebased history) counts as 0.

Writes section "rq2" of results/numbers.json and results/figures/rq2_time_to_first_edit.pdf/.png.
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from lifelines import KaplanMeierFitter
from statsmodels.stats.proportion import proportion_confint

from common import DERIVED, FIGURES, update_numbers

HORIZONS = (7, 30, 90, 180)
X_MAX = 180
COLOR, BASE = "#2a78d6", "#8a8984"
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e4e3df"


def wilson(k, n):
    lo, hi = proportion_confint(k, n, alpha=0.05, method="wilson")
    return {"k": int(k), "n": int(n), "p": k / n, "ci_lo": lo, "ci_hi": hi}


def km(durations, events, label):
    f = KaplanMeierFitter(label=label).fit(durations, events)
    ci = f.confidence_interval_survival_function_
    out = {"n": int(len(durations)), "events": int(events.sum())}
    for h in HORIZONS:
        s = float(f.survival_function_at_times(h).iloc[0])
        idx = ci.index[ci.index <= h][-1]
        lo, hi = ci.loc[idx].iloc[0], ci.loc[idx].iloc[1]
        out[f"d{h}"] = {"p": 1 - s, "ci_lo": float(1 - hi), "ci_hi": float(1 - lo),
                        "at_risk": int((durations >= h).sum())}
    med = f.median_survival_time_
    out["median_days"] = None if np.isinf(med) else float(med)
    return f, out


def event_cols(df, col):
    t = df[col].where(df[col].notna(), df.age_days).clip(lower=0).astype(float)
    return t, df[col].notna().astype(int)


def main():
    df = pd.read_parquet(DERIVED / "living_features.parquet")
    n = len(df)
    t_edit, e_edit = event_cols(df, "days_to_first_edit")
    t_rev, e_rev = event_cols(df, "days_to_first_revision")
    negative = int((df.days_to_first_revision < 0).sum() + (df.days_to_first_edit < 0).sum())

    f_edit, edit = km(t_edit, e_edit, "first other edit")
    f_rev, rev = km(t_rev, e_rev, "first revision (any)")

    strata = {}
    for col, levels in (("creator", ("human", "agent")), ("bulk_class", ("1", "2-4", "5-9", "10+")),
                        ("created_in_archive_commit", (False, True))):
        strata[col] = {}
        for lv in levels:
            m = (df[col] == lv).to_numpy()
            strata[col][str(lv).lower()] = km(t_edit[m], e_edit[m], str(lv))[1]

    # ---- who edits --------------------------------------------------------------------------------
    ed = df[df["group"] == "edited"]
    tot = {a: int(df[f"edits_{a}"].sum()) for a in ("human", "agent", "bot")}
    n_edits = sum(tot.values())
    first = ed.first_edit_actor.value_counts()
    trans = pd.crosstab(ed.creator, ed.first_edit_actor)
    who = {
        "other_edits": n_edits,
        "other_edits_by_actor": {a: wilson(k, n_edits) for a, k in tot.items()},
        "first_edit_actor": {a: wilson(int(first.get(a, 0)), len(ed)) for a in ("human", "agent", "bot")},
        "creator_x_first_editor": {c: {a: int(trans.loc[c].get(a, 0)) for a in trans.columns} for c in trans.index},
        "agent_first_edit_by_creator": {c: wilson(int(trans.loc[c].get("agent", 0)), int(trans.loc[c].sum()))
                                        for c in ("human", "agent") if c in trans.index},
    }

    update_numbers("rq2", {
        "horizons_days": list(HORIZONS), "negative_times_set_to_0": negative,
        "naive_revised": wilson(int(e_rev.sum()), n), "edited": wilson(int(e_edit.sum()), n),
        "km_first_edit": edit, "km_first_revision": rev, "km_first_edit_by": strata, "who_edits": who,
    })

    # ---- figure -----------------------------------------------------------------------------------
    plt.rcParams.update({"font.family": "serif", "font.size": 8, "axes.edgecolor": INK2,
                         "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2, "pdf.fonttype": 42})
    fig, ax = plt.subplots(figsize=(3.4, 1.8))
    for f, color, ls, label in ((f_rev, BASE, (0, (4, 2)), "Any revision (incl. archive merges)"),
                                (f_edit, COLOR, "-", "Other edit (maintenance)")):
        sf = f.survival_function_
        ci = f.confidence_interval_survival_function_
        x = sf.index.to_numpy()
        keep = x <= X_MAX
        ax.fill_between(x[keep], 100 * (1 - ci.iloc[keep, 1]), 100 * (1 - ci.iloc[keep, 0]), step="post",
                        color=color, alpha=0.18, linewidth=0, zorder=1)
        ax.step(x[keep], 100 * (1 - sf.iloc[keep, 0]), where="post", color=color, linestyle=ls, linewidth=1.4,
                zorder=2)
        y_end = 100 * (1 - float(f.survival_function_at_times(X_MAX).iloc[0]))
        ax.text(X_MAX * 0.98, y_end + 1.5, label, ha="right", va="bottom", fontsize=6.5, color=INK)
    ax.set_xlim(0, X_MAX)
    ax.set_ylim(0, None)
    ax.set_xticks(range(0, X_MAX + 1, 30))
    ax.set_xlabel("Days since the living spec was created")
    ax.set_ylabel("Living specs revised (%)")
    ax.yaxis.grid(True, color=GRID, linewidth=0.5, zorder=0)
    ax.spines[["top", "right"]].set_visible(False)
    at_risk = int((t_edit >= X_MAX).sum())
    ax.text(X_MAX * 0.98, 1, f"at risk at {X_MAX} d: {at_risk:,}", ha="right", va="bottom", fontsize=6, color=INK2)
    fig.tight_layout(pad=0.3)
    FIGURES.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGURES / "rq2_time_to_first_edit.pdf", metadata={"CreationDate": None})
    fig.savefig(FIGURES / "rq2_time_to_first_edit.png", dpi=200)

    # ---- console ----------------------------------------------------------------------------------
    pct = lambda r: f"{100 * r['p']:.1f}% [{100 * r['ci_lo']:.1f}, {100 * r['ci_hi']:.1f}]"
    print(f"living specs {n:,}; negative times set to 0: {negative}")
    for name, r in (("first other edit", edit), ("first revision (baseline)", rev)):
        print(f"{name:<27} events {r['events']:,}; median {r['median_days']}; " +
              "; ".join(f"{h} d {pct(r[f'd{h}'])} (at risk {r[f'd{h}']['at_risk']:,})" for h in HORIZONS))
    for col, s in strata.items():
        print(f"by {col}: " + "; ".join(f"{k} 90 d {pct(v['d90'])} (n {v['n']:,})" for k, v in s.items()))
    print("other edits by actor:", {a: pct(r) for a, r in who["other_edits_by_actor"].items()})
    print("first edit by:", {a: pct(r) for a, r in who["first_edit_actor"].items()})
    print("agent first edit by creator:", {c: pct(r) for c, r in who["agent_first_edit_by_creator"].items()})


if __name__ == "__main__":
    main()
