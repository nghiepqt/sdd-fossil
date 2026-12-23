"""RQ3 comparison of repository rates and pushes. Run from the package root."""
import duckdb
import numpy as np
from scipy.stats import hypergeom

db = duckdb.connect()
db.sql("SET TimeZone='UTC'")
db.sql("""create view f as select l.*, s.file_first_commit_sha as sha
from 'data/derived/msr_v2/living_features.parquet' l
join 'data/raw/spec_files.parquet' s using (file_url_sha16)""")
assert db.sql("select count(*)=count(distinct file_url_sha16) and count(*)=count(sha) from f").fetchone()[0]
print("oldest file in days", db.sql("select max(age_days) from f").fetchone()[0])


def compare(a, b, days):
    m = np.array(db.sql(f"""with obs as (select repo_name, "group"='{a}' as e,
    days_repo_push_after_creation>={days} as y from f
    where "group" in ('{a}','{b}') and age_days>={days})
    select countif(e and y), countif(e), countif(not e and y), countif(not e)
    from obs group by repo_name order by repo_name""").fetchall())
    def gap(r):
        return 100 * (r[0] / r[1] - r[2] / r[3])
    rng = np.random.default_rng(20261222)
    draws = [gap(m[rng.integers(len(m), size=len(m))].sum(0)) for _ in range(2000)]
    s = m.sum(0)
    print(days, a, b, s, gap(s), np.percentile(draws,[2.5,97.5]))


for days in (30, 90):
    for group in ('fossil', 'edited'):
        compare(group, 'never_no_placeholder', days)


def rates(repo, flag, keep):
    n = np.bincount(repo, minlength=len(keep))[keep]
    k = np.bincount(repo, flag, minlength=len(keep))[keep].astype(int)
    assert min(n) >= 3
    # Evaluate each distinct repository size once and weight by its frequency.
    sizes, freq = np.unique(n, return_counts=True)
    null = hypergeom(n.sum(), k.sum(), sizes)
    lo = np.average(null.cdf(sizes//10), weights=freq)
    hi = np.average(null.sf(sizes-sizes//10-1), weights=freq)
    a, b = (10*k <= n).mean(), (10*k >= 9*n).mean()
    return 100*np.array([a, lo, b, hi, a+b, lo+hi, (k==0).mean()])


repo, commit, fossil, edited = db.sql("""
select dense_rank() over(order by repo_name)-1 as repo,
       dense_rank() over(order by repo_name,sha)-1 as batch,
       "group"='fossil' as fossil, "group"='edited' as edited
from f order by file_url_sha16""").fetchnumpy().values()
print("observed and expected low, high, combined, then observed zero (%)")
eligible = np.bincount(repo)>=3
for name, flag in [('fossil', fossil), ('edited', edited)]:
    print(name, eligible.sum(), rates(repo,flag,eligible))
_, first = np.unique(commit, return_index=True)
same = np.bincount(repo[first], minlength=len(eligible))>=3
print('same repositories, all files', same.sum(), rates(repo,fossil,same))
rng = np.random.default_rng(20261222)
runs = []
for _ in range(100):
    order = rng.permutation(len(repo))
    _, first = np.unique(commit[order], return_index=True)
    chosen = order[first]
    runs.append(rates(repo[chosen], fossil[chosen], same))
print('same repositories, one per creation commit', same.sum(), np.mean(runs,axis=0))
