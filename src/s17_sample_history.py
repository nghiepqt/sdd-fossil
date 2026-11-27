"""RQ2/RQ3 on the coding sample: fixed specs (who filled the placeholder) and code drift, from git history.

SpecMine holds only spec-file commits, so this step clones the repositories of the coding sample
(labels/sample_frame.csv: 747 specs in 561 repositories) and reads their history.

  python s17_sample_history.py collect <clone_dir> [--limit N] [--workers W]   # network; resumable
  python s17_sample_history.py summarize                                      # no network

collect: per repository, a blobless clone (git clone --filter=blob:none --no-checkout); a cached result per
repository in <clone_dir>/_results/, so a stopped run resumes. Per spec, from the snapshot commit in file_url
(the SHA after /blob/), without --follow (as SpecMine):
- spec_commits_git: commits touching the spec path (a check against SpecMine's revision counts);
- first_has_placeholder / snapshot_has_placeholder: PLACEHOLDER_LOOSE_REGEX (common.py) on the file at its
  creation commit and at the snapshot; fixed = first has it, snapshot not;
- for fixed specs: the first commit whose version no longer has it; its actor (the s13 rule: a Co-authored-by
  trailer, author name or e-mail naming a known AI agent, or a name with the word "agent" = agent; "[bot]" =
  bot; else human) and whether that commit adds files under changes/archive/ (an archive merge);
- code drift: commits that touch any path outside an openspec/ folder, by author date, up to the snapshot.
  Main measure: at least one such commit more than LAG_DAYS days after the spec's creation, for specs at least
  MIN_AGE_DAYS old (commits in the first days are mostly the implementation of the archived change itself).
  The naive measure (any code commit after creation) is kept for comparison.
Writes data/derived/sample_history.csv (one row per item; no author names or e-mails).

summarize: section "sample_history" of results/numbers.json.
"""
import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency
from statsmodels.stats.proportion import proportion_confint

from common import DERIVED, PLACEHOLDER_LOOSE_REGEX, ROOT, SNAPSHOT_END, update_numbers
from s13_living_features import AGENT_NAME_RE, AGENT_RE

FRAME = ROOT / "labels" / "sample_frame.csv"
OUT = DERIVED / "sample_history.csv"
CODE_PATHSPEC = [".", ":(glob,exclude)**/openspec/**"]
LAG_DAYS = 30        # code commits in the first LAG_DAYS days are the implementation of the change, not drift
MIN_AGE_DAYS = 60    # drift is judged only for specs with at least MIN_AGE_DAYS - LAG_DAYS days to show it
PH = re.compile(PLACEHOLDER_LOOSE_REGEX)
AGENT = re.compile(AGENT_RE.removeprefix("(?i)"), re.I)
AGENT_NAME = re.compile(AGENT_NAME_RE.removeprefix("(?i)"), re.I)
TRAILER = re.compile(r"(?im)^co-authored-by:.*$")
SEP, END = "\x1f", "\x1e"


def git(*args, cwd, timeout=600):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=timeout,
                          encoding="utf-8", errors="replace")


def actor(name, email, message):
    trailers = " | ".join(TRAILER.findall(message or ""))
    who = f"{name or ''} {email or ''}"
    if AGENT.search(trailers) or AGENT.search(who) or AGENT_NAME.search(name or ""):
        return "agent"
    if "[bot]" in who.lower():
        return "bot"
    return "human"


def has_placeholder(cwd, sha, path):
    r = git("show", f"{sha}:{path}", cwd=cwd, timeout=300)
    return None if r.returncode else bool(PH.search(r.stdout))


def spec(cwd, row):
    m = re.search(r"/blob/([0-9a-f]{40})/", row.file_url)
    out = {"item_id": row.Index}
    if not m:
        return out | {"status": "no_snapshot_sha"}
    snap = m.group(1)
    if git("cat-file", "-e", f"{snap}^{{commit}}", cwd=cwd).returncode:
        return out | {"status": "snapshot_sha_missing"}
    log = git("log", f"--format=%H{SEP}%aI{SEP}%an{SEP}%ae{SEP}%B{END}", snap, "--", row.file_path, cwd=cwd)
    commits = [c.strip("\n").split(SEP) for c in log.stdout.split(END) if c.strip()]
    if not commits:
        return out | {"status": "path_missing"}
    commits.reverse()   # oldest first
    first, created = commits[0][0], commits[0][1]
    out |= {"status": "ok", "spec_commits_git": len(commits), "created_git": created}
    first_ph = has_placeholder(cwd, first, row.file_path)
    snap_ph = has_placeholder(cwd, snap, row.file_path)
    out |= {"first_has_placeholder": first_ph, "snapshot_has_placeholder": snap_ph,
            "fixed": bool(first_ph and snap_ph is False)}
    if out["fixed"]:
        for sha, _, name, email, msg in commits[1:]:
            if has_placeholder(cwd, sha, row.file_path) is False:
                added = git("show", "--diff-filter=A", "--name-only", "--format=", sha, cwd=cwd).stdout
                out |= {"filled_actor": actor(name, email, msg),
                        "filled_in_archive_commit": "changes/archive/" in added,
                        "filled_commit_index": commits.index([sha, _, name, email, msg])}
                break
    # Code commits by AUTHOR date (as the spec's creation date). --since (a committer-date filter) only
    # narrows the log, with a 7-day margin for rebased commits; the author dates decide.
    since = dt.datetime.fromisoformat(created)
    dates = git("log", "--format=%aI", f"--since={(since - dt.timedelta(days=7)).isoformat()}", snap, "--",
                *CODE_PATHSPEC, cwd=cwd).stdout.split()
    days = sorted((dt.datetime.fromisoformat(d) - since).total_seconds() / 86400 for d in dates)
    after = [x for x in days if x > 0]
    out |= {"code_commits_after": len(after),
            "code_commits_30d": sum(x <= LAG_DAYS for x in after),
            "code_commits_after_lag": sum(x > LAG_DAYS for x in after),
            "days_to_first_code_commit": round(after[0], 2) if after else None,
            "days_to_first_code_commit_after_lag": round(next((x for x in after if x > LAG_DAYS), float("nan")), 2)
            if any(x > LAG_DAYS for x in after) else None}
    return out


def repo(clone_dir, name, rows, recompute=False):
    cache = clone_dir / "_results" / f"{name.replace('/', '__')}.json"
    if cache.exists():
        res = json.loads(cache.read_text())
        if not recompute or all(r["status"] == "clone_failed" for r in res):
            return res
    d = clone_dir / name.replace("/", "__")
    if not d.exists():
        url = f"https://github.com/{name}.git"
        r = git("clone", "-q", "--filter=blob:none", "--no-checkout", url, str(d), cwd=clone_dir, timeout=1800)
        if r.returncode:
            res = [{"item_id": i, "status": "clone_failed"} for i in rows.index]
            cache.write_text(json.dumps(res))
            return res
    res = []
    for row in rows.itertuples():
        try:
            res.append(spec(d, row))
        except Exception as e:   # one broken spec must not stop the repository
            res.append({"item_id": row.Index, "status": f"error: {type(e).__name__}"})
    cache.write_text(json.dumps(res))
    return res


def collect(args):
    clone_dir = Path(args.clone_dir).resolve()
    (clone_dir / "_results").mkdir(parents=True, exist_ok=True)
    frame = pd.read_csv(FRAME, dtype=str).set_index("item_id")
    repos = sorted(frame.repo_name.unique())[: args.limit] if args.limit else sorted(frame.repo_name.unique())
    print(f"{len(repos)} repositories, {frame.repo_name.isin(repos).sum()} specs -> {clone_dir}", file=sys.stderr)
    results, t0 = [], dt.datetime.now()
    with ThreadPoolExecutor(args.workers) as ex:
        futs = {ex.submit(repo, clone_dir, r, frame[frame.repo_name == r], args.recompute): r for r in repos}
        for n, f in enumerate(as_completed(futs), 1):
            results += f.result()
            if n % 10 == 0 or n == len(repos):
                print(f"{n}/{len(repos)} repos, {(dt.datetime.now() - t0).seconds}s", file=sys.stderr)
    df = pd.DataFrame(results).set_index("item_id").sort_index()
    df = frame[["group", "repo_name", "age_days", "revisions"]].join(df, how="inner")
    df.to_csv(OUT)
    print(df.status.value_counts().to_dict())


def wilson(k, n):
    if n == 0:
        return None
    lo, hi = proportion_confint(k, n, alpha=0.05, method="wilson")
    return {"k": int(k), "n": int(n), "p": k / n, "ci_lo": lo, "ci_hi": hi}


def summarize(_args):
    df = pd.read_csv(OUT, dtype={"item_id": str}).set_index("item_id")
    ok = df[df.status == "ok"].copy()
    for c in ("first_has_placeholder", "snapshot_has_placeholder", "fixed", "filled_in_archive_commit"):
        if c in ok:
            ok[c] = ok[c].map({True: True, False: False, "True": True, "False": False})
    ok["drift"] = ok.code_commits_after_lag > 0          # main measure: code moved on after the first LAG_DAYS
    ok["any_after"] = ok.code_commits_after > 0          # old, naive measure: any code commit after creation
    ed, fo = ok[ok.group == "edited"], ok[ok.group == "fossil"]
    fixed = ed[ed.fixed == True]   # noqa: E712
    first_ph = ed[ed.first_has_placeholder == True]   # noqa: E712
    old = ok[ok.age_days.astype(int) >= MIN_AGE_DAYS]

    def test(d, col):
        t = pd.crosstab(d.group, d[col])
        chi2, p, _, _ = chi2_contingency(t, correction=False)
        return {"chi2": float(chi2), "p_value": float(p), "cramers_v": float(np.sqrt(chi2 / t.to_numpy().sum()))}
    share = lambda d, col: {g: wilson(int(v[col].sum()), len(v)) for g, v in d.groupby("group")}
    res = {
        "items": int(len(df)), "status": df.status.value_counts().to_dict(),
        "repos_ok": int(ok.repo_name.nunique()), "repos": int(df.repo_name.nunique()),
        "spec_commits_match_specmine": wilson(int((ok.spec_commits_git == ok.revisions.astype(int) + 1).sum()),
                                              len(ok)),
        "fossil_still_unrevised_in_git": wilson(int((fo.spec_commits_git == 1).sum()), len(fo)),
        "edited_first_has_placeholder": wilson(len(first_ph), len(ed)),
        "edited_fixed": wilson(len(fixed), len(ed)),
        "fixed_among_first_placeholder": wilson(len(fixed), len(first_ph)),
        "filled_actor": {a: wilson(int((fixed.filled_actor == a).sum()), int(fixed.filled_actor.notna().sum()))
                         for a in ("human", "agent", "bot")},
        "filled_in_archive_commit": wilson(int((fixed.filled_in_archive_commit == True).sum()),   # noqa: E712
                                           int(fixed.filled_in_archive_commit.notna().sum())),
        "drift_definition": {"lag_days": LAG_DAYS, "min_age_days": MIN_AGE_DAYS,
                             "rule": "a code commit (outside openspec/) more than lag_days after the spec's creation, "
                                     "author dates; specs at least min_age_days old"},
        "drift": share(old, "drift"), "drift_test": test(old, "drift"),
        "any_code_after_creation": share(old, "any_after"), "any_code_after_creation_test": test(old, "any_after"),
        "code_commits_first_30d_share_of_after": {
            g: float(v.code_commits_30d.sum() / max(v.code_commits_after.sum(), 1)) for g, v in old.groupby("group")},
        "code_commits_after_lag_median": {g: float(v.code_commits_after_lag.median()) for g, v in old.groupby("group")},
        "days_to_first_code_commit_median": {g: float(v.days_to_first_code_commit.median())
                                             for g, v in ok.groupby("group")},
    }
    update_numbers("sample_history", res)
    pct = lambda r: "n/a" if r is None else f"{100 * r['p']:.1f}% [{100 * r['ci_lo']:.1f}, {100 * r['ci_hi']:.1f}] (n {r['n']})"
    print("status:", res["status"], "| repos ok", res["repos_ok"], "/", res["repos"])
    print("git spec commits = SpecMine revisions + 1:", pct(res["spec_commits_match_specmine"]))
    print("fossils still unrevised in git:", pct(res["fossil_still_unrevised_in_git"]))
    print("edited: first version had placeholder", pct(res["edited_first_has_placeholder"]),
          "| fixed", pct(res["edited_fixed"]), "| fixed among those", pct(res["fixed_among_first_placeholder"]))
    print("filled by:", {a: pct(r) for a, r in res["filled_actor"].items()},
          "| in archive commit:", pct(res["filled_in_archive_commit"]))
    print(f"code drift (commit > {LAG_DAYS} d after creation; specs >= {MIN_AGE_DAYS} d):",
          {g: pct(r) for g, r in res["drift"].items()}, "| V", round(res["drift_test"]["cramers_v"], 3))
    print("naive (any code commit after creation):", {g: pct(r) for g, r in res["any_code_after_creation"].items()},
          "| V", round(res["any_code_after_creation_test"]["cramers_v"], 3))
    print("share of post-creation code commits in the first 30 d:",
          {g: round(v, 3) for g, v in res["code_commits_first_30d_share_of_after"].items()})
    print("median code commits after the lag:", res["code_commits_after_lag_median"],
          "| median days to first code commit:", res["days_to_first_code_commit_median"])


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect")
    c.add_argument("clone_dir")
    c.add_argument("--limit", type=int)
    c.add_argument("--workers", type=int, default=8)
    c.add_argument("--recompute", action="store_true", help="re-read every cloned repository (no new clones)")
    sub.add_parser("summarize")
    args = ap.parse_args()
    collect(args) if args.cmd == "collect" else summarize(args)


if __name__ == "__main__":
    main()
