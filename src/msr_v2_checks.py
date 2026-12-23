"""Run from the replication root after s23 and bash src/run_msr_v2.sh."""
import duckdb
db=duckdb.connect()
db.sql("SET TimeZone='UTC'")
db.sql("create view f as from 'data/derived/msr_v2/living_features.parquet'")
for q in [
"""select count(*), count(*) filter(where commit_history_status='done' and cf.file_url_sha16 is not null) from 'data/raw/spec_files.parquet' sf left join 'data/raw/spec_content_features.parquet' cf using(file_url_sha16) where spec_tool='openspec' and spec_role='living'""",
"""select "group", count(*),count(*) filter(revisions=1),count(*) filter(revisions>=2), count(*) filter(other_edits=1),sum(edits_agent),sum(edits_bot),sum(edits_human),count(repo_active),sum(repo_active), count(*) filter(age_days>=90), count(*) filter(age_days>=90 and days_repo_push_after_creation>=90) from f group by all""",
"""select "group", count(*),count(*) filter(llm_body_completeness='complete'),count(*) filter(llm_implementation_extent='none'),count(*) filter(llm_implementation_extent in ('dominant','substantial')),count(*) filter(N_body_completeness=llm_body_completeness),count(*) filter(T_body_completeness=llm_body_completeness) from 'labels/v2_labels.csv' group by all""",
"""select count(*),median(revisions),quantile_disc(revisions,0.9),max(revisions) from f where revisions>0"""
]: print(db.sql(q).fetchall())

# Percentile intervals for edited minus fossil shares, resampling repositories jointly.
import numpy as np
queries = {
    '30-day push': ('f', 'repo_active', 'age_days>=30'),
    '90-day push': ('f', 'days_repo_push_after_creation>=90', 'age_days>=90'),
    'complete': ("'labels/v2_labels.csv'", "llm_body_completeness='complete'", 'true'),
    'no detail': ("'labels/v2_labels.csv'", "llm_implementation_extent='none'", 'true'),
}
for label,(source,measure,eligible) in queries.items():
    rows=db.sql(f"""
        with obs as (select repo_name, "group"='edited' as e, ({measure}) as y
        from {source} where "group" in ('edited','fossil') and {eligible})
        select countif(e and y), countif(e), countif(not e and y), countif(not e)
        from obs group by repo_name order by repo_name
    """).fetchall()
    m=np.array(rows)
    def gap(matrix):
        a,b,c,d=matrix.sum(axis=0)
        return 100*(a/b-c/d)
    rng=np.random.default_rng(20261222)
    draws=[gap(m[rng.integers(len(m),size=len(m))]) for _ in range(2000)]
    print(label,len(m),gap(m),np.percentile(draws,[2.5,97.5]))

# Additional sensitivity checks, run alongside the original comparisons.
import runpy
runpy.run_path("src/msr_review_checks.py")
runpy.run_path("src/msr_v2_round2_checks.py")
