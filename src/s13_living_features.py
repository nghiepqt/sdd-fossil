"""RQ2-RQ4: one row of automatic features per OpenSpec living spec (no human or LLM labels needed).

Inputs: the raw SpecMine tables (via common.connect) and data/derived/living_revisions.parquet (s06).
Outputs: data/derived/living_features.parquet, data/derived/commit_actor_examples.csv (for a manual check of
the actor rule) and section "features" of results/numbers.json.

Definitions (team defaults of 2026-11-26; also in README.md, "Key definitions"):
- Group (RQ4): fossil = never revised + placeholder; never_no_placeholder = never revised, no placeholder (RQ3
  baseline); merge_only = revised only by archive merges; edited = at least one other edit (s06).
- Actor of a commit, in this order:
  agent = a Co-authored-by trailer naming a known AI coding agent, or an author login/name of one
          (AGENT_RE), or an author name containing the word "agent";
  bot   = otherwise, author_type 'Bot' or a login/name ending in "[bot]";
  human = everything else (including authors not linked to a GitHub account).
  Limitation: an agent that leaves no trailer and commits under a person's account counts as human.
- Bulk creation: number of living specs of the same repository created in the same commit.
- Repository activity: the repository was pushed at least ACTIVE_DAYS days after the spec was created
  (repo_pushed_at, last push before the July 2026 crawl). Undefined (NULL) for specs younger than
  ACTIVE_DAYS days at the snapshot, which had no chance to show it.
- Dates are author dates (authored_at), as SpecMine's file_first_commit_at. Time to the first other edit is
  censored at the snapshot (SNAPSHOT_END) for specs without one.
"""
import pandas as pd

from common import DERIVED, SNAPSHOT_END, connect, update_numbers

ACTIVE_DAYS = 30
AGENT_RE = (r"(?i)\b(claude|anthropic|copilot|cursor|codex|openai|chatgpt|gpt-[0-9]|opencode|gemini|jules|devin|"
            r"aider|windsurf|codeium|cline|roo ?code|kilo[ -]?code|kiro|amp|mistral vibe|coderabbit|sisyphus|claude-flow|"
            r"qwen|kimi|glm|trae|augment|junie|ai agent)\b")
AGENT_NAME_RE = r"(?i)\bagents?\b"
TOOL_RES = [("claude", r"(?i)claude|anthropic"), ("copilot", r"(?i)copilot"), ("cursor", r"(?i)cursor"),
            ("codex", r"(?i)codex|openai|chatgpt|gpt-[0-9]")]
GROUPS = ("fossil", "never_no_placeholder", "merge_only", "edited")


def actor_sql(alias):
    """SQL for the actor class and agent tool of commit rows `alias` (columns of spec_file_commits)."""
    trailers = f"array_to_string(regexp_extract_all({alias}.message, '(?i)co-authored-by:[^\\n]*'), ' | ')"
    who = f"coalesce({alias}.author_login, '') || ' ' || coalesce({alias}.author_name, '')"
    is_agent = (f"(regexp_matches({trailers}, '{AGENT_RE}') OR regexp_matches({who}, '{AGENT_RE}') "
                f"OR regexp_matches(coalesce({alias}.author_name, ''), '{AGENT_NAME_RE}'))")
    is_bot = (f"(coalesce({alias}.author_type, '') = 'Bot' OR regexp_matches({who}, '(?i)\\[bot\\]'))")
    agent_text = f"({trailers} || ' ' || {who})"
    tool = "CASE " + " ".join(f"WHEN regexp_matches({agent_text}, '{r}') THEN '{t}'" for t, r in TOOL_RES) \
        + " ELSE 'other' END"
    return (f"CASE WHEN {is_agent} THEN 'agent' WHEN {is_bot} THEN 'bot' ELSE 'human' END",
            f"CASE WHEN {is_agent} THEN {tool} END")


def label(s):
    """Categorical values as strings, with n/a for undefined (NULL) values."""
    return s.astype(object).where(s.notna(), "n/a").astype(str)


def shares(df, col, by="group"):
    t = pd.crosstab(df[by], label(df[col]), normalize="index")
    n = df.groupby(by)[col].count()
    return {g: {"n_defined": int(n[g]), **{str(k): float(v) for k, v in t.loc[g].items()}} for g in t.index}


def main():
    con = connect()
    actor, tool = actor_sql("c")
    con.sql(f"""CREATE TABLE commits AS
        SELECT c.file_url_sha16, c.repo_name, c.seq_from_oldest, c.commit_sha,
               CAST(c.authored_at AS TIMESTAMP) AS authored_at,
               coalesce(c.author_id::VARCHAR, lower(c.author_name)) AS author_key,
               c.author_login IS NULL AS author_unlinked,
               {actor} AS actor, {tool} AS agent_tool
        FROM spec_file_commits c JOIN living l USING (file_url_sha16)""")
    con.sql(f"""CREATE TABLE rev AS
        SELECT r.file_url_sha16, r.seq_from_oldest, r.is_merge, c.authored_at, c.actor, c.agent_tool
        FROM read_parquet('{DERIVED / 'living_revisions.parquet'}') r
        JOIN commits c USING (file_url_sha16, seq_from_oldest)""")
    n_rev, n_living_rev = con.sql("SELECT count(*), (SELECT sum(revisions) FROM living) FROM rev").fetchone()
    assert n_rev == n_living_rev, "living_revisions.parquet is out of date: re-run s06"

    # All spec files of a repository (any tool/role) give its number of spec authors.
    con.sql("""CREATE TABLE repo AS
        SELECT l.repo_name, count(DISTINCT l.file_url_sha16) AS repo_n_living,
               any_value(a.n_authors) AS repo_n_spec_authors
        FROM living l JOIN (
            SELECT c.repo_name, count(DISTINCT coalesce(c.author_id::VARCHAR, lower(c.author_name))) AS n_authors
            FROM spec_file_commits c GROUP BY 1) a USING (repo_name)
        GROUP BY 1""")
    con.sql(f"""CREATE TABLE feat AS
        WITH r AS (
            SELECT file_url_sha16, count(*) AS revisions, count(*) FILTER (WHERE is_merge) AS merges,
                   count(*) FILTER (WHERE NOT is_merge) AS other_edits,
                   min(authored_at) AS first_revision_at,
                   min(authored_at) FILTER (WHERE NOT is_merge) AS first_edit_at,
                   arg_min(actor, authored_at) FILTER (WHERE NOT is_merge) AS first_edit_actor,
                   count(*) FILTER (WHERE NOT is_merge AND actor = 'agent') AS edits_agent,
                   count(*) FILTER (WHERE NOT is_merge AND actor = 'bot') AS edits_bot,
                   count(*) FILTER (WHERE NOT is_merge AND actor = 'human') AS edits_human
            FROM rev GROUP BY 1),
        cr AS (SELECT file_url_sha16, actor AS creator, agent_tool AS creator_agent_tool,
                      author_unlinked AS creator_unlinked
               FROM commits WHERE seq_from_oldest = 1),
        bulk AS (SELECT repo_name, file_first_commit_sha, count(*) AS bulk_n FROM living GROUP BY 1, 2),
        arch AS (SELECT DISTINCT repo_name, file_first_commit_sha AS sha FROM spec_files
                 WHERE spec_tool = 'openspec' AND spec_role = 'archived' AND commit_history_status = 'done')
        SELECT l.file_url_sha16, l.repo_name, l.file_path,
               l.placeholder = 1 AS placeholder,
               CASE WHEN l.revisions = 0 AND l.placeholder = 1 THEN 'fossil'
                    WHEN l.revisions = 0 THEN 'never_no_placeholder'
                    WHEN coalesce(r.other_edits, 0) = 0 THEN 'merge_only' ELSE 'edited' END AS "group",
               l.revisions, coalesce(r.merges, 0) AS merges, coalesce(r.other_edits, 0) AS other_edits,
               CAST(l.file_first_commit_at AS TIMESTAMP) AS created_at,
               date_diff('day', CAST(l.file_first_commit_at AS TIMESTAMP), TIMESTAMP '{SNAPSHOT_END}') AS age_days,
               cr.creator, cr.creator_agent_tool, cr.creator_unlinked,
               b.bulk_n,
               CASE WHEN b.bulk_n = 1 THEN '1' WHEN b.bulk_n <= 4 THEN '2-4' WHEN b.bulk_n <= 9 THEN '5-9'
                    ELSE '10+' END AS bulk_class,
               a.sha IS NOT NULL AS created_in_archive_commit,
               date_diff('day', CAST(l.file_first_commit_at AS TIMESTAMP), r.first_revision_at) AS days_to_first_revision,
               date_diff('day', CAST(l.file_first_commit_at AS TIMESTAMP), r.first_edit_at) AS days_to_first_edit,
               r.first_edit_actor, coalesce(r.edits_agent, 0) AS edits_agent,
               coalesce(r.edits_bot, 0) AS edits_bot, coalesce(r.edits_human, 0) AS edits_human,
               date_diff('day', CAST(l.file_first_commit_at AS TIMESTAMP), CAST(l.repo_pushed_at AS TIMESTAMP))
                   AS days_repo_push_after_creation,
               CASE WHEN date_diff('day', CAST(l.file_first_commit_at AS TIMESTAMP), TIMESTAMP '{SNAPSHOT_END}')
                         < {ACTIVE_DAYS} THEN NULL
                    ELSE date_diff('day', CAST(l.file_first_commit_at AS TIMESTAMP),
                                   CAST(l.repo_pushed_at AS TIMESTAMP)) >= {ACTIVE_DAYS} END AS repo_active,
               rp.repo_n_living, rp.repo_n_spec_authors, l.repo_stars, l.repo_fork = 1 AS repo_fork,
               cf.n_bytes, cf.n_lines, cf.n_words, cf.n_headings, cf.n_shall, cf.n_scenario_blocks,
               cf.n_code_fences, cf.n_delta_headers, cf.n_todo, cf.is_tiny = 1 AS is_tiny, cf.lang
        FROM living l
        LEFT JOIN r USING (file_url_sha16)
        JOIN cr USING (file_url_sha16)
        JOIN bulk b ON b.repo_name = l.repo_name AND b.file_first_commit_sha = l.file_first_commit_sha
        LEFT JOIN arch a ON a.repo_name = l.repo_name AND a.sha = l.file_first_commit_sha
        JOIN repo rp ON rp.repo_name = l.repo_name
        JOIN spec_content_features cf USING (file_url_sha16)""")
    # Fixed row order: later steps draw random samples by row position (s16).
    con.sql(f"COPY (SELECT * FROM feat ORDER BY file_url_sha16) TO '{DERIVED / 'living_features.parquet'}' (FORMAT parquet)")
    df = con.sql("SELECT * FROM feat ORDER BY file_url_sha16").df()

    # ---- checks against s06 (numbers.json revision_split) --------------------------------------
    assert len(df) == con.sql("SELECT count(*) FROM living").fetchone()[0]
    assert (df.revisions == df.merges + df.other_edits).all()
    counts = df["group"].value_counts().to_dict()

    # ---- actor rule: commit-level shares and examples for a manual check ------------------------
    by_actor = con.sql("""SELECT actor, count(*) AS n, count(DISTINCT commit_sha) AS commits
        FROM commits GROUP BY 1""").df().set_index("actor")
    tools = con.sql("""SELECT agent_tool, count(DISTINCT commit_sha) FROM commits WHERE actor = 'agent'
        GROUP BY 1""").fetchall()
    con.sql(f"""COPY (
        SELECT actor, author_login, author_name, author_type, n_commits, trailers
        FROM (SELECT *, row_number() OVER (PARTITION BY actor ORDER BY n_commits DESC, author_name, author_login,
                                                   author_type, trailers) AS rk
              FROM (SELECT x.actor, c.author_login, c.author_name, c.author_type,
                           array_to_string(regexp_extract_all(c.message, '(?i)co-authored-by:[^\\n<]*'), ' | ')
                               AS trailers,
                           count(DISTINCT c.commit_sha) AS n_commits
                    FROM spec_file_commits c JOIN commits x USING (file_url_sha16, seq_from_oldest)
                    GROUP BY ALL))
        WHERE rk <= 40 ORDER BY actor, rk)
        TO '{DERIVED / 'commit_actor_examples.csv'}' (HEADER)""")

    num = lambda s: {g: {"median": float(v.median()), "p25": float(v.quantile(.25)), "p75": float(v.quantile(.75))}
                     for g, v in s.groupby(df["group"])}
    update_numbers("features", {
        "definitions": {"active_days": ACTIVE_DAYS, "agent_regex": AGENT_RE, "agent_name_regex": AGENT_NAME_RE,
                        "dates": "author dates; censored at snapshot " + SNAPSHOT_END},
        "n": int(len(df)), "groups": {g: int(counts.get(g, 0)) for g in GROUPS},
        "commit_rows_by_actor": {a: int(r.n) for a, r in by_actor.iterrows()},
        "commits_by_actor": {a: int(r.commits) for a, r in by_actor.iterrows()},
        "agent_commits_by_tool": {t: int(k) for t, k in tools},
        "creator_unlinked_share": float(df.creator_unlinked.mean()),
        "creator": shares(df, "creator"),
        "bulk_class": shares(df, "bulk_class"),
        "created_in_archive_commit": shares(df, "created_in_archive_commit"),
        "repo_active": shares(df, "repo_active"),
        "first_edit_actor": shares(df[df["group"] == "edited"], "first_edit_actor"),
        "age_days": num(df.age_days), "n_lines": num(df.n_lines), "n_shall": num(df.n_shall),
        "n_scenario_blocks": num(df.n_scenario_blocks), "repo_n_living": num(df.repo_n_living),
        "repo_n_spec_authors": num(df.repo_n_spec_authors),
    })

    # ---- console report -------------------------------------------------------------------------
    print(f"living specs: {len(df):,}; groups: {counts}")
    print("commit rows by actor:", by_actor.n.to_dict(), "| agent commits by tool:", dict(tools))
    for col in ("creator", "bulk_class", "created_in_archive_commit", "repo_active"):
        print(f"\n{col} (share within group; n/a = undefined)")
        print(pd.crosstab(df["group"], label(df[col]), normalize="index").reindex(GROUPS).round(3).to_string())
    print("\nfirst other edit by (edited specs):",
          df.loc[df["group"] == "edited", "first_edit_actor"].value_counts(normalize=True).round(3).to_dict())
    print("median n_lines by group:", df.groupby("group").n_lines.median().reindex(GROUPS).to_dict())


if __name__ == "__main__":
    main()
