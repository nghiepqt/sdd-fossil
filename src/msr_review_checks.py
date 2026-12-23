"""Run from the replication root after the MSR v2 workflow and s23."""
import duckdb
import numpy as np
from scipy.stats import hypergeom

db = duckdb.connect()
db.sql("SET TimeZone='UTC'")
db.sql("create view r as from 'data/derived/msr_v2/living_revisions.parquet'")
db.sql("""create view f as
select * from 'data/derived/msr_v2/living_features.parquet' left join (
select file_url_sha16, max(authored_at::timestamptz::date) as last_rev
from r join 'data/raw/spec_file_commits.parquet' using(file_url_sha16,seq_from_oldest)
group by 1) using(file_url_sha16)""")
db.sql("create view labels as from 'labels/v2_labels.csv'")
sizes, fossils = np.array(db.sql("""select count(*), countif("group"='fossil')
from f group by repo_name""").fetchall()).T
N, K = sizes.sum(), fossils.sum()
print('files, fossils, repos', N, K, len(sizes))
for cutoff in (3, 5, 10):
    n, k = sizes[sizes >= cutoff], fossils[sizes >= cutoff]
    # Shuffle labels only among eligible files, preserving repository sizes.
    null = hypergeom.cdf(n//10, n.sum(), k.sum(), n) + hypergeom.sf(n-n//10-1, n.sum(), k.sum(), n)
    lo, hi = (10*k <= n).sum(), (10*k >= 9*n).sum()
    print('minimum, repos, low, high, extreme %, expected %', cutoff, len(n),
          lo, hi, 100*(lo+hi)/len(n), 100*null.mean())
for pattern in [r'archive', r'archive|sync spec', r'archive|sync[-_ ]*spec', r'archive|sync.{0,20}spec|spec.{0,20}sync']:
    x, y, z, w = db.sql("""with flags as (
    select *, regexp_matches(coalesce(message,''), ?, 'i') as hit from r)
    select count(*), sum(is_merge), countif(not is_merge and hit),
    count(distinct file_url_sha16) filter(where not is_merge and not hit) from flags""",
    params=[pattern]).fetchone()
    print(pattern, x,y,z,w,100*z/(x-y),100*(z+y)/x,100*w/N)


def compare(source, outcome, eligible):
    m = np.array(db.sql(f"""
    with obs as (select repo_name, "group"='edited' as e, ({outcome}) as y
    from {source} where "group" in ('edited','fossil') and ({eligible}))
    select countif(e and y), countif(e), countif(not e and y), countif(not e)
    from obs group by repo_name order by repo_name""").fetchall())
    def gap(rows):
        a,b,c,d = rows.sum(axis=0)
        return 100*(a/b-c/d)
    rng = np.random.default_rng(20261222)
    draws = [gap(m[rng.integers(len(m),size=len(m))]) for _ in range(2000)]
    print(eligible, m.sum(axis=0), gap(m), np.percentile(draws,[2.5,97.5]))


for rule in ('true', 'days_to_first_edit < 30', 'last_rev - created_at::date < 30'):
    compare('f', 'repo_active', f"""age_days>=30 and ("group"='fossil' or {rule})""")
compare('labels', "llm_implementation_extent in ('dominant','substantial')", 'true')
