"""RQ3: targeted code drift. Did the code that implements a living spec's capability change after the spec?

s17 measures drift at the repository level: any non-spec commit more than LAG_DAYS days after the spec's
creation. Such a commit may touch code unrelated to the spec. This script narrows drift to the spec's own code.

Link (no network). A living spec <prefix>specs/<cap>/spec.md was created or extended by archived changes whose
delta specs sit at <prefix>changes/archive/<dir>/specs/<cap>/spec.md (SpecMine spec_files, role archived). We
keep the changes whose delta was committed no later than the living spec's creation, and take the code paths
their tasks.md names, as resolved on the git tree by SpecMine (openspec_code_refs: exists_at_anchor = 1,
resolved_path; paths inside openspec/ dropped). These are the spec's "linked code paths".

  python s27_targeted_drift.py link                       # coverage on the sample and the population
  python s27_targeted_drift.py collect <clone_dir>        # network; resumable, reuses s17's clone layout
  python s27_targeted_drift.py summarize                  # no network

collect: for each sampled spec that has linked paths and git history (s17 status ok), in a blobless clone:
commits touching the linked paths, by author date, up to the snapshot commit (git log without --follow, as
s17), and how many linked paths still exist at the snapshot. Main measure, as s17: at least one commit on the
linked paths more than LAG_DAYS days after creation, for specs at least MIN_AGE_DAYS old.

Writes data/derived/targeted_drift_links.csv, data/derived/targeted_drift.csv and section "targeted_drift" of
results/numbers.json.
"""
import argparse
import datetime as dt
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency

from common import DERIVED, RAW, ROOT, update_numbers
from s17_sample_history import LAG_DAYS, MIN_AGE_DAYS, git, wilson

FRAME = ROOT / "labels" / "sample_frame.csv"
HISTORY = DERIVED / "sample_history.csv"
LINKS = DERIVED / "targeted_drift_links.csv"
OUT = DERIVED / "targeted_drift.csv"

LINK_SQL = f"""
WITH living AS (
    SELECT *, regexp_extract(file_path, '^(.*)specs/([^/]+)/spec\\.md$', 1) AS prefix,
              regexp_extract(file_path, '^(.*)specs/([^/]+)/spec\\.md$', 2) AS cap
    FROM items),
deltas AS (
    SELECT repo_name, CAST(file_first_commit_at AS TIMESTAMPTZ) AS delta_at,
           regexp_extract(file_path, '^(.*)changes/archive/([^/]+)/specs/([^/]+)/spec\\.md$', 1) AS prefix,
           regexp_extract(file_path, '^(.*)changes/archive/([^/]+)/specs/([^/]+)/spec\\.md$', 2) AS change_dir,
           regexp_extract(file_path, '^(.*)changes/archive/([^/]+)/specs/([^/]+)/spec\\.md$', 3) AS cap
    FROM read_parquet('{RAW / "spec_files.parquet"}')
    WHERE spec_tool = 'openspec' AND spec_role = 'archived'
      AND regexp_matches(file_path, '^(.*)changes/archive/([^/]+)/specs/([^/]+)/spec\\.md$')),
refs AS (
    SELECT repo_name, artifact_path, resolved_path
    FROM read_parquet('{RAW / "openspec_code_refs.parquet"}')
    WHERE exists_at_anchor = 1 AND resolved_path IS NOT NULL AND resolved_path NOT LIKE '%openspec/%')
SELECT l.key, count(DISTINCT d.change_dir) AS n_changes, list(DISTINCT r.resolved_path) AS paths
FROM living l
JOIN deltas d ON d.repo_name = l.repo_name AND d.prefix = l.prefix AND d.cap = l.cap
             AND d.delta_at <= l.created_at
JOIN refs r ON r.repo_name = l.repo_name AND r.artifact_path = l.prefix || 'changes/archive/' || d.change_dir || '/tasks.md'
GROUP BY l.key
"""


def link_paths(con, items):
    """items: DataFrame with key, repo_name, file_path, created_at -> {key: (n_changes, [paths])}."""
    con.register("items", items)
    got = con.sql(LINK_SQL).df()
    return {r.key: (int(r.n_changes), sorted(r.paths)) for r in got.itertuples()}


def link(_args):
    import duckdb
    con = duckdb.connect()
    frame = pd.read_csv(FRAME, dtype=str)
    items = pd.DataFrame({"key": frame.item_id, "repo_name": frame.repo_name, "file_path": frame.file_path,
                          "created_at": pd.to_datetime(frame.file_first_commit_at, utc=True)})
    got = link_paths(con, items)
    frame["n_changes"] = frame.item_id.map(lambda i: got.get(i, (0, []))[0])
    frame["n_paths"] = frame.item_id.map(lambda i: len(got.get(i, (0, []))[1]))
    frame["paths"] = frame.item_id.map(lambda i: json.dumps(got.get(i, (0, []))[1]))
    frame[["item_id", "group", "repo_name", "file_path", "n_changes", "n_paths", "paths"]].to_csv(LINKS, index=False)

    # Population coverage: every living spec in the fossil and edited groups (s13), same link rule.
    feats = con.sql(f"SELECT file_url_sha16 AS key, repo_name, file_path, created_at, \"group\", age_days "
                    f"FROM read_parquet('{DERIVED / 'living_features.parquet'}') "
                    f"WHERE \"group\" IN ('fossil', 'edited')").df()
    feats["created_at"] = pd.to_datetime(feats.created_at, utc=True)
    pop = link_paths(con, feats[["key", "repo_name", "file_path", "created_at"]])
    feats["linked"] = feats.key.isin(pop.keys())
    old = feats[feats.age_days >= MIN_AGE_DAYS]
    res = {
        "rule": "code paths named in tasks.md of archived changes whose delta spec for the same capability was "
                "committed no later than the living spec's creation (openspec_code_refs, exists_at_anchor = 1, "
                "outside openspec/)",
        "sample_linked": {g: wilson(int((v.n_paths > 0).sum()), len(v)) for g, v in frame.groupby("group")},
        "sample_paths_median": {g: float(v[v.n_paths > 0].n_paths.median()) for g, v in frame.groupby("group")},
        "population_linked": {g: wilson(int(v.linked.sum()), len(v)) for g, v in feats.groupby("group")},
        "population_linked_aged": {g: wilson(int(v.linked.sum()), len(v)) for g, v in old.groupby("group")},
    }
    update_numbers("targeted_drift_link", res)
    pct = lambda r: f"{100 * r['p']:.1f}% (n {r['n']})"
    print("sample linked:", {g: pct(r) for g, r in res["sample_linked"].items()},
          "| median paths", res["sample_paths_median"])
    print("population linked:", {g: pct(r) for g, r in res["population_linked"].items()},
          "| aged:", {g: pct(r) for g, r in res["population_linked_aged"].items()})


def spec(cwd, row, paths, created):
    m = re.search(r"/blob/([0-9a-f]{40})/", row.file_url)
    out = {"item_id": row.item_id}
    if not m:
        return out | {"status": "no_snapshot_sha"}
    snap = m.group(1)
    if git("cat-file", "-e", f"{snap}^{{commit}}", cwd=cwd).returncode:
        return out | {"status": "snapshot_sha_missing"}
    since = dt.datetime.fromisoformat(created)
    pathspec = [f":(literal){p}" for p in paths]
    log = git("log", "--format=%H\x1f%aI", f"--since={(since - dt.timedelta(days=7)).isoformat()}", snap, "--",
              *pathspec, cwd=cwd, timeout=1200)
    if log.returncode:
        return out | {"status": "log_failed"}
    days = sorted((dt.datetime.fromisoformat(line.split("\x1f")[1]) - since).total_seconds() / 86400
                  for line in log.stdout.split("\n") if line.strip())
    after = [x for x in days if x > 0]
    exists = git("ls-tree", "-r", "--name-only", snap, "--", *pathspec, cwd=cwd, timeout=600)
    present = set(exists.stdout.split("\n")) & set(paths) if not exists.returncode else set()
    return out | {"status": "ok", "n_paths": len(paths), "n_paths_at_snapshot": len(present),
                  "linked_commits_after": len(after),
                  "linked_commits_30d": sum(x <= LAG_DAYS for x in after),
                  "linked_commits_after_lag": sum(x > LAG_DAYS for x in after),
                  "days_to_first_linked_commit_after_lag":
                      round(next(x for x in after if x > LAG_DAYS), 2) if any(x > LAG_DAYS for x in after) else None}


def repo(clone_dir, name, rows):
    cache = clone_dir / "_results_s27" / f"{name.replace('/', '__')}.json"
    if cache.exists():
        return json.loads(cache.read_text())
    d = clone_dir / name.replace("/", "__")
    if not d.exists():
        r = git("clone", "-q", "--filter=blob:none", "--no-checkout", f"https://github.com/{name}.git", str(d),
                cwd=clone_dir, timeout=1800)
        if r.returncode:
            res = [{"item_id": i, "status": "clone_failed"} for i in rows.item_id]
            cache.write_text(json.dumps(res))
            return res
    res = []
    for row in rows.itertuples():
        try:
            res.append(spec(d, row, json.loads(row.paths), row.created_git))
        except Exception as e:   # one broken spec must not stop the repository
            res.append({"item_id": row.item_id, "status": f"error: {type(e).__name__}"})
    cache.write_text(json.dumps(res))
    return res


def collect(args):
    clone_dir = Path(args.clone_dir).resolve()
    (clone_dir / "_results_s27").mkdir(parents=True, exist_ok=True)
    links = pd.read_csv(LINKS, dtype={"item_id": str})
    hist = pd.read_csv(HISTORY, dtype={"item_id": str})[["item_id", "status", "created_git"]]
    frame = pd.read_csv(FRAME, dtype=str)[["item_id", "file_url"]]
    todo = (links.merge(hist, on="item_id").merge(frame, on="item_id")
            .query("status == 'ok' and n_paths > 0"))
    repos = sorted(todo.repo_name.unique())[: args.limit]
    print(f"{len(repos)} repositories, {todo.repo_name.isin(repos).sum()} specs -> {clone_dir}", file=sys.stderr)
    results = []
    with ThreadPoolExecutor(args.workers) as ex:
        futs = {ex.submit(repo, clone_dir, r, todo[todo.repo_name == r]): r for r in repos}
        for n, f in enumerate(as_completed(futs), 1):
            results += f.result()
            if n % 25 == 0:
                print(f"  {n}/{len(repos)} repositories", file=sys.stderr)
    pd.DataFrame(results).sort_values("item_id").to_csv(OUT, index=False)
    print(f"wrote {OUT} ({len(results)} rows)", file=sys.stderr)


def summarize(_args):
    df = pd.read_csv(OUT, dtype={"item_id": str})
    frame = pd.read_csv(FRAME, dtype={"item_id": str})[["item_id", "group", "age_days"]]
    hist = pd.read_csv(HISTORY, dtype={"item_id": str})[["item_id", "code_commits_after_lag"]]
    df = df.merge(frame, on="item_id").merge(hist, on="item_id")
    ok = df[df.status == "ok"].copy()
    old = ok[ok.age_days.astype(int) >= MIN_AGE_DAYS].copy()
    old["drift"] = old.linked_commits_after_lag > 0
    old["repo_drift"] = old.code_commits_after_lag > 0
    old["all_gone"] = old.n_paths_at_snapshot == 0

    def test(d, col):
        t = pd.crosstab(d.group, d[col])
        if t.shape != (2, 2):
            return None
        chi2, p, _, _ = chi2_contingency(t, correction=False)
        return {"chi2": float(chi2), "p_value": float(p), "cramers_v": float(np.sqrt(chi2 / t.to_numpy().sum()))}
    share = lambda d, col: {g: wilson(int(v[col].sum()), len(v)) for g, v in d.groupby("group")}
    rd = old[old.repo_drift]
    res = {
        "items": int(len(df)), "status": df.status.value_counts().to_dict(),
        "definition": {"lag_days": LAG_DAYS, "min_age_days": MIN_AGE_DAYS,
                       "rule": "a commit touching a linked code path more than lag_days after the spec's creation "
                               "(author dates, up to the snapshot commit); specs at least min_age_days old"},
        "aged_n": {g: int(len(v)) for g, v in old.groupby("group")},
        "drift": share(old, "drift"), "drift_test": test(old, "drift"),
        "drift_given_repo_drift": share(rd, "drift"),
        "all_paths_gone_at_snapshot": share(old, "all_gone"),
        "linked_commits_after_lag_median_if_drift": {
            g: float(v[v.drift].linked_commits_after_lag.median()) for g, v in old.groupby("group")},
        "repo_drift_same_specs": share(old, "repo_drift"),
    }
    update_numbers("targeted_drift", res)
    pct = lambda r: "n/a" if r is None else f"{100 * r['p']:.1f}% [{100 * r['ci_lo']:.1f}, {100 * r['ci_hi']:.1f}] (n {r['n']})"
    print("status:", res["status"])
    print("aged specs with linked paths:", res["aged_n"])
    print(f"targeted drift (linked code commit > {LAG_DAYS} d):", {g: pct(r) for g, r in res["drift"].items()},
          "| V", None if res["drift_test"] is None else round(res["drift_test"]["cramers_v"], 3))
    print("repo-level drift on the same specs:", {g: pct(r) for g, r in res["repo_drift_same_specs"].items()})
    print("targeted drift among repo-drift specs:", {g: pct(r) for g, r in res["drift_given_repo_drift"].items()})
    print("all linked paths gone at snapshot:", {g: pct(r) for g, r in res["all_paths_gone_at_snapshot"].items()})
    print("median linked commits after lag (drifted):", res["linked_commits_after_lag_median_if_drift"])


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("link").set_defaults(fn=link)
    c = sub.add_parser("collect")
    c.add_argument("clone_dir")
    c.add_argument("--limit", type=int)
    c.add_argument("--workers", type=int, default=8)
    c.set_defaults(fn=collect)
    sub.add_parser("summarize").set_defaults(fn=summarize)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
