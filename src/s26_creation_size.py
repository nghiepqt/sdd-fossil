"""RQ4: spec size at creation, to replace the snapshot size, which edits can change (reverse causality).

SpecMine has no per-commit file sizes, so the first version of each edited living spec is fetched from GitHub
(raw.githubusercontent.com/<repo>/<creation commit>/<path>; network, no token). A fossil has zero revisions, so its
size at creation is its snapshot size (n_lines of spec_content_features); fossils are fetched only for a check
sample of VALIDATE fossils, whose fetched line count must equal SpecMine's n_lines.

Line count: the number of "\\n" + 1, which is SpecMine's n_lines rule (checked on the validation sample).
Paths: SpecMine histories do not follow renames (s03), so the creation commit holds the file at the snapshot path.

Usage (from the repository root):
  python src/s26_creation_size.py collect [--workers W]   # network; resumable (rows already in the CSV are skipped)

Writes data/derived/creation_size.csv: file_url_sha16, group, role (edited / validate), status (ok / http_<code> /
error), n_lines_creation, n_bytes_creation. The analysis is in s16 (feature size_class_creation).
"""
import argparse
import csv
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

from common import DERIVED, connect

OUT = DERIVED / "creation_size.csv"
FIELDS = ["file_url_sha16", "group", "role", "status", "n_lines_creation", "n_bytes_creation"]
VALIDATE, SEED = 300, 20261207
UA = {"User-Agent": "specmine-research-script"}


def targets():
    con = connect()
    return con.sql(f"""
        WITH lf AS (SELECT file_url_sha16, "group" FROM '{DERIVED / "living_features.parquet"}'
                    WHERE "group" IN ('edited', 'fossil')),
             val AS (SELECT file_url_sha16 FROM lf WHERE "group" = 'fossil'
                     ORDER BY hash(file_url_sha16 || '{SEED}') LIMIT {VALIDATE}),
             first AS (SELECT file_url_sha16, repo_name, file_path, commit_sha FROM spec_file_commits
                       WHERE seq_from_oldest = 1)
        SELECT lf.file_url_sha16, lf."group",
               CASE WHEN lf."group" = 'edited' THEN 'edited' ELSE 'validate' END AS role,
               f.repo_name, f.file_path, f.commit_sha
        FROM lf JOIN first f USING (file_url_sha16)
        WHERE lf."group" = 'edited' OR lf.file_url_sha16 IN (SELECT file_url_sha16 FROM val)
        ORDER BY lf.file_url_sha16""").df()


def fetch(row):
    url = (f"https://raw.githubusercontent.com/{row.repo_name}/{row.commit_sha}/"
           f"{urllib.parse.quote(row.file_path)}")
    out = {"file_url_sha16": row.file_url_sha16, "group": row.group, "role": row.role,
           "n_lines_creation": "", "n_bytes_creation": ""}
    for attempt in range(4):
        try:
            b = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read()
            out.update(status="ok", n_lines_creation=b.count(b"\n") + 1, n_bytes_creation=len(b))
            return out
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < 3:
                time.sleep(2 ** attempt * 5)
                continue
            out["status"] = f"http_{e.code}"
            return out
        except Exception:
            if attempt < 3:
                time.sleep(2 ** attempt * 2)
                continue
            out["status"] = "error"
            return out


def collect(workers):
    t = targets()
    done = set()
    if OUT.exists():
        with OUT.open() as f:
            done = {r["file_url_sha16"] for r in csv.DictReader(f)}
    todo = t[~t.file_url_sha16.isin(done)]
    print(f"{len(t)} targets ({(t.role == 'edited').sum()} edited, {(t.role == 'validate').sum()} validate), "
          f"{len(todo)} to fetch", file=sys.stderr)
    new = not OUT.exists()
    with OUT.open("a", newline="") as f, ThreadPoolExecutor(workers) as ex:
        w = csv.DictWriter(f, FIELDS)
        if new:
            w.writeheader()
        futs = [ex.submit(fetch, r) for r in todo.itertuples()]
        for i, fu in enumerate(as_completed(futs), 1):
            w.writerow(fu.result())
            if i % 500 == 0:
                f.flush()
                print(f"  {i}/{len(todo)}", file=sys.stderr)


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect")
    c.add_argument("--workers", type=int, default=8)
    a = p.parse_args()
    if a.cmd == "collect":
        collect(a.workers)


if __name__ == "__main__":
    main()
