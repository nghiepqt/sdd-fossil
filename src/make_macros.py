"""Turn results/numbers.json into LaTeX macros (proposal/numbers.tex and report/numbers.tex).

The LaTeX sources use these macros only; no number is typed by hand.
"""
import json

from common import NUMBERS, ROOT


def i(x):   # integer with LaTeX thousands separator
    return f"{int(x):,}".replace(",", "{,}")


def pct(x, d=1):
    return f"{100 * x:.{d}f}\\%"


def ci(w, d=1):
    return f"[{100 * w['ci_lo']:.{d}f}, {100 * w['ci_hi']:.{d}f}]\\%"


def build(n):
    h, c, r, a = n["headline"], n["cohort"], n["repo_fossil"], n["age_filtered"]
    k = r[f"k{r['k_main']}"]
    m = {
        # dataset and cohort
        "numSpecFiles": i(h["spec_files"]), "numRepos": i(h["repos"]),
        "numCohortSpecs": i(c["cohort_specs"]), "numDroppedSpecs": i(c["dropped_specs"]),
        "numNoHistory": i(c["no_commit_history"]), "numNoContent": i(c["no_content"]),
        "numNoBoth": i(c["no_history_and_no_content"]),
        "numCommitTable": i(c["commit_table_rows"]), "numCohortCommits": i(c["commit_rows_in_cohort"]),
        "numOrphanCommits": i(c["commit_rows_for_files_not_in_spec_files"]),
        "numOpenSpecFiles": i(h["openspec_files"]), "numOpenSpecRepos": i(h["openspec_repos"]),
        "pctOpenSpecFiles": pct(h["openspec_share_of_files"]),
        "numOpenSpecFilesCohort": i(sum(h["openspec_roles_cohort"].values())),
        "pctOpenSpecFilesCohort": pct(sum(h["openspec_roles_cohort"].values()) / c["cohort_specs"]),
        "numLiving": i(h["living"]), "numLivingRepos": i(h["living_repos"]),
        "numDelta": i(h["openspec_roles_cohort"]["change_proposal"]),
        "numArchived": i(h["openspec_roles_cohort"]["archived"]),
        # living-spec headline
        "pctNeverRevised": pct(h["never_revised"]["p"]), "ciNeverRevised": ci(h["never_revised"]),
        "pctPlaceholder": pct(h["placeholder"]["p"]), "ciPlaceholder": ci(h["placeholder"]),
        "numFossils": i(h["fossil"]["k"]), "pctFossil": pct(h["fossil"]["p"]), "ciFossil": ci(h["fossil"]),
        "numPlaceholderRevised": i(h["placeholder_revised"]["k"]),
        "pctPlaceholderRevised": pct(h["placeholder_revised"]["p"]),
        "pctNoPlaceholder": pct(h["no_placeholder"]["p"]),
        "numFossilRepos": i(h["fossil_repos"]), "pctTopFossilRepo": pct(h["top_fossil_repo_share"], 2),
        "pctArchivedNeverRevised": pct(h["openspec_role_never_revised"]["archived"]["p"]),
        "pctDeltaNeverRevised": pct(h["openspec_role_never_revised"]["change_proposal"]["p"]),
        # file age
        "numLivingYoungThirty": i(h["living_younger_than_30d"]),
        "pctLivingYoungThirty": pct(h["living_younger_than_30d"] / h["living"], 0),
        "pctLivingYoungNinety": pct(h["living_younger_than_90d"] / h["living"], 0),
        "numLivingOldNinety": i(a["min_age_90d"]["living"]),
        "pctNeverRevisedOldNinety": pct(a["min_age_90d"]["never_revised"]["p"]),
        "pctFossilOldNinety": pct(a["min_age_90d"]["fossil"]["p"]),
        # repo-level distribution (RQ2b step 1)
        "numRepoK": str(r["k_main"]), "numReposK": i(k["repos"]),
        "pctReposZeroFossil": pct(k["share_zero"], 0), "pctReposAllFossil": pct(k["share_one"], 0),
        "pctReposExtreme": pct(k["share_extreme"], 0),
    }
    if "sample_size" in n:   # s04_sample_sizes.py
        s = n["sample_size"]
        m |= {"numRevised": i(s["revised"]["population"]),
              "pctConfSample": pct(s["confidence"], 0),
              "numSampleFossils": i(s["fossil"]["n_margin_05"]),
              "numSampleFossilsTen": i(s["fossil"]["n_margin_10"]),
              "numSampleRevised": i(s["revised"]["n_margin_05"]),
              "numSampleRevisedTen": i(s["revised"]["n_margin_10"])}
    if "sample_size" in n and "edited" in n["sample_size"]:
        s = n["sample_size"]
        m |= {"numFossilsCodedPop": i(s["fossil_archive_text"]["population"]),
              "numSampleFossilsCoded": i(s["fossil_archive_text"]["n_margin_05"]),
              "numSampleEdited": i(s["edited"]["n_margin_05"])}
    if "bootstrap" in n:   # s07_bootstrap.py
        b = n["bootstrap"]
        bm = b["metrics"]
        m |= {"numBootB": i(b["B"]), "numBootRepos": i(b["repos"]),
              "bciNeverRevised": ci(bm["never_revised"]), "bciPlaceholder": ci(bm["placeholder"]),
              "bciFossil": ci(bm["fossil"]), "bciPlaceholderRevised": ci(bm["placeholder_revised"]),
              "bciTypeEdited": ci(bm["edited"]), "bciTypeMergeOnly": ci(bm["merge_only"]),
              "bciArchiveMerges": ci(bm["archive_merge_share_of_revisions"]),
              "bciFossilOldNinety": ci(bm["fossil_min_age_90d"])}
    if "samples" in n:   # s08_draw_samples.py
        sp = n["samples"]
        g = sp["groups"]
        m |= {"numSampleCap": i(sp["cap_per_repo"]),
              "numPilot": i(2 * sp["pilot_per_group"]), "numDoubleCode": i(2 * sp["double_per_group"]),
              "numDoublePerGroup": i(sp["double_per_group"]), "numFallbackPerGroup": i(sp["fallback_per_group"]),
              "numSampleFossilRepos": i(g["fossil"]["repos_in_sample"]),
              "numSampleEditedRepos": i(g["edited"]["repos_in_sample"])}
    if "pilot" in n and "fields" in n["pilot"]:   # s09_pilot_codebook.py (codebook v0)
        pf = n["pilot"]["fields"]
        st = n["pilot"]["taxonomy_b_stop_rule"]
        kap = lambda x: r"\textbf{n/a}" if x is None else f"{x:.2f}"
        m |= {"kappaPilotReq": kap(pf["requirements_extent"]["kappa"]),
              "kappaPilotImpl": kap(pf["implementation_extent"]["kappa"]),
              "kappaPilotCompleteness": kap(pf["completeness"]["kappa"]),
              "pctPilotAgreeImpl": pct(pf["implementation_extent"]["agreement"], 0),
              "pctPilotSpecOfWorkMax": pct(max(st[c]["share_spec_of_work"] for c in ("coder1", "coder2")), 0),
              "numRecheck": i(n["pilot"]["recheck"]["n"])}
        if "recheck_v1" in n["pilot"]:
            rf = n["pilot"]["recheck_v1"]["fields"]
            m |= {"kappaRecheckReq": kap(rf["requirements_extent"]["kappa"]),
                  "kappaRecheckReqLin": kap(rf["requirements_extent"]["kappa_linear"]),
                  "kappaRecheckImpl": kap(rf["implementation_extent"]["kappa"]),
                  "kappaRecheckImplLin": kap(rf["implementation_extent"]["kappa_linear"]),
                  "pctRecheckAgreeCompleteness": pct(rf["body_completeness"]["agreement"], 0)}
        if "recheck2_v1" in n["pilot"]:
            r2 = n["pilot"]["recheck2_v1"]["fields"]
            m |= {"kappaRecheckTwoImpl": kap(r2["implementation_extent"]["kappa"]),
                  "kappaRecheckTwoImplLin": kap(r2["implementation_extent"]["kappa_linear"]),
                  "pctRecheckTwoAgreeImpl": pct(r2["implementation_extent"]["agreement"], 0),
                  "pctRecheckTwoAgreeReq": pct(r2["requirements_extent"]["agreement"], 0)}
    if "double" in n:   # s10_double_agreement.py
        dd = n["double"]["fields"]
        kap2 = lambda x: r"\textbf{n/a}" if x is None else f"{x:.2f}"
        m |= {"numDoubleCoded": i(n["double"]["items_coded"]),
              "numDoubleDisagree": i(n["double"]["items_with_disagreement"]),
              "pctDoubleAgreeReq": pct(dd["requirements_extent"]["all"]["agreement"], 0),
              "kappaDoubleReq": kap2(dd["requirements_extent"]["all"]["kappa"]),
              "kappaDoubleReqLin": kap2(dd["requirements_extent"]["all"]["kappa_linear"]),
              "acDoubleReq": kap2(dd["requirements_extent"]["all"]["ac1"]),
              "pctDoubleAgreeImpl": pct(dd["implementation_extent"]["all"]["agreement"], 0),
              "kappaDoubleImpl": kap2(dd["implementation_extent"]["all"]["kappa"]),
              "kappaDoubleImplLin": kap2(dd["implementation_extent"]["all"]["kappa_linear"]),
              "acDoubleImpl": kap2(dd["implementation_extent"]["all"]["ac1"]),
              "numDoubleImplOffTwo": i(dd["implementation_extent"]["all"]["off_by_two_or_more"]),
              "pctDoubleAgreeCompleteness": pct(dd["body_completeness"]["all"]["agreement"], 0),
              "kappaDoubleCompleteness": kap2(dd["body_completeness"]["all"]["kappa"]),
              "acDoubleCompleteness": kap2(dd["body_completeness"]["all"]["ac1"])}
    if "double_round1" in n:   # s10_double_agreement.py, first round of coder N
        r1 = n["double_round1"]["fields"]
        kap = lambda x: r"\textbf{n/a}" if x is None else f"{x:.2f}"
        m |= {"kappaRoundOneImpl": kap(r1["implementation_extent"]["kappa"]),
              "kappaRoundOneReq": kap(r1["requirements_extent"]["kappa"])}
    if "renames" in n:
        rn = n["renames"]
        m |= {"numRenameChecked": i(rn["checked"]),
              "numRenamePlainMatch": i(rn["archived"]["specmine_equals_plain"] + rn["living"]["specmine_equals_plain"]),
              "numRenameLivingChecked": i(rn["living"]["checked"]),
              "numRenameLivingTrue": i(rn["living"]["follow_hops"].get("living_rename", 0))}
    if "revision_split" in n:   # s06_revision_split.py
        rs = n["revision_split"]
        t, t90, v = rs["type_by_placeholder"], rs["type_by_placeholder_min_age_90d"], rs["validation"]
        m |= {"numRevisions": i(rs["revisions"]), "numArchiveMerges": i(rs["archive_merges"]),
              "numOtherEdits": i(rs["other_edits"]),
              "pctArchiveMerges": pct(rs["merge_share"]["p"]), "ciArchiveMerges": ci(rs["merge_share"]),
              "numTypePhFreeUnrevised": i(t["none"]["no_placeholder"]["k"]),
              "pctTypePhFreeUnrevised": pct(t["none"]["no_placeholder"]["p"]),
              "numTypeMergeOnly": i(t["merge_only"]["total"]["k"]),
              "pctTypeMergeOnly": pct(t["merge_only"]["total"]["p"]),
              "numTypeEdited": i(t["edited"]["total"]["k"]),
              "pctTypeEdited": pct(t["edited"]["total"]["p"]), "ciTypeEdited": ci(t["edited"]["total"]),
              "numPhMergeOnly": i(t["merge_only"]["placeholder"]["k"]),
              "pctPhMergeOnly": pct(t["merge_only"]["placeholder"]["p"]),
              "ciPhMergeOnly": ci(t["merge_only"]["placeholder"]),
              "numPhEdited": i(t["edited"]["placeholder"]["k"]),
              "pctPhEdited": pct(t["edited"]["placeholder"]["p"]),
              "pctTypeEditedOldNinety": pct(t90["edited"]["total"]["p"]),
              "pctPhMergeOnlyOldNinety": pct(t90["merge_only"]["placeholder"]["p"]),
              "numMedianOtherEdits": i(rs["other_edits_per_edited_spec"]["median"]),
              "numPNinetyOtherEdits": i(rs["other_edits_per_edited_spec"]["p90"]),
              "pctMsgArchiveMerge": pct(v["msg_archive"]["merge"]["p"]),
              "pctMsgArchiveOther": pct(v["msg_archive"]["other"]["p"])}
    v2 = lambda x: f"{x:.2f}"   # an effect size (Cramer's V, rank-biserial)
    if "features" in n:   # s13_living_features.py
        fe = n["features"]
        rows = fe["commit_rows_by_actor"]
        m |= {"pctAgentCommitRows": pct(rows["agent"] / sum(rows.values())),
              "numAgentCommits": i(fe["commits_by_actor"]["agent"]),
              "numAgentCommitsClaude": i(fe["agent_commits_by_tool"]["claude"]),
              "numActiveDays": i(fe["definitions"]["active_days"]),
              "pctCreatorUnlinked": pct(fe["creator_unlinked_share"])}
    if "rq2" in n:   # s14_rq2_maintenance.py
        q = n["rq2"]
        ke, kr, by, w = q["km_first_edit"], q["km_first_revision"], q["km_first_edit_by"], q["who_edits"]
        for h, word in ((7, "Seven"), (30, "Thirty"), (90, "Ninety"), (180, "OneEighty")):
            m |= {f"pctEditBy{word}": pct(ke[f"d{h}"]["p"]), f"ciEditBy{word}": ci(ke[f"d{h}"]),
                  f"pctRevBy{word}": pct(kr[f"d{h}"]["p"]), f"numAtRiskEdit{word}": i(ke[f"d{h}"]["at_risk"])}
        m |= {"pctEditNinetyHumanCreated": pct(by["creator"]["human"]["d90"]["p"]),
              "pctEditNinetyAgentCreated": pct(by["creator"]["agent"]["d90"]["p"]),
              "pctEditNinetyBulkOne": pct(by["bulk_class"]["1"]["d90"]["p"]),
              "pctEditNinetyBulkTen": pct(by["bulk_class"]["10+"]["d90"]["p"]),
              "pctEditNinetyArchive": pct(by["created_in_archive_commit"]["true"]["d90"]["p"]),
              "pctEditNinetyNotArchive": pct(by["created_in_archive_commit"]["false"]["d90"]["p"]),
              "pctEditsByAgent": pct(w["other_edits_by_actor"]["agent"]["p"]),
              "ciEditsByAgent": ci(w["other_edits_by_actor"]["agent"]),
              "pctFirstEditAgent": pct(w["first_edit_actor"]["agent"]["p"]),
              "pctAgentFirstEditAgentCreator": pct(w["agent_first_edit_by_creator"]["agent"]["p"]),
              "pctAgentFirstEditHumanCreator": pct(w["agent_first_edit_by_creator"]["human"]["p"]),
              # share of the 180-day first-edit incidence already reached at 30 days
              "pctThirtyOfOneEighty": pct(ke["d30"]["p"] / ke["d180"]["p"], 0),
              "ppEditThirtyToOneEighty": f"{100 * (ke['d180']['p'] - ke['d30']['p']):.1f}"}
    if "rq3" in n:   # s15_rq3_fossils.py
        q = n["rq3"]
        old = [k for k in q if k.startswith("repo_active_min_age_")][0]
        for key, word in (("repo_active", "Active"), (old, "ActiveOld"), ("created_by_agent", "Agent"),
                          ("bulk_10plus", "BulkTen"), ("created_in_archive_commit", "ArchiveCommit")):
            m |= {f"pctFossil{word}": pct(q[key]["fossil"]["p"]),
                  f"pctNeverNoPh{word}": pct(q[key]["never_no_placeholder"]["p"]),
                  f"vThree{word}": v2(q[key]["cramers_v"])}
        nu, s = q["numeric"], q["sample"]
        m |= {"numMedLinesFossil": i(nu["n_lines"]["fossil"]["median"]),
              "numMedLinesNeverNoPh": i(nu["n_lines"]["never_no_placeholder"]["median"]),
              "vMaxRankBiserial": v2(max(abs(r["rank_biserial"]) for r in nu.values())),
              "numNeverNoPh": i(q["n"]["never_no_placeholder"]),
              "numFossilActivityUndefined": i(q["fossil_by_activity"]["undefined_younger_than_30d"]),
              # codebook v1 labels of the 200 double-coded specs: a consistency check only (v2 in labels_v2)
              "pctCompleteVoneFossilT": pct(s["complete_v1"]["tran"]["fossil"]["p"], 0),
              "pctCompleteVoneFossilN": pct(s["complete_v1"]["nghiep"]["fossil"]["p"], 0),
              "pctCompleteVoneEditedT": pct(s["complete_v1"]["tran"]["edited"]["p"], 0),
              "pctCompleteVoneEditedN": pct(s["complete_v1"]["nghiep"]["edited"]["p"], 0),
              "numBodyLinesFossil": i(s["body_lines"]["fossil"]["median"]),
              "numBodyLinesEdited": i(s["body_lines"]["edited"]["median"])}
    if "rq4" in n:   # s16_rq4_compare.py
        q = n["rq4"]
        names = {"size_class": "Size", "created_in_archive_commit": "ArchiveCommit", "repo_active": "Active",
                 "repo_size_class": "RepoSize", "bulk_class": "Bulk", "repo_authors": "Authors",
                 "creator": "Agent"}
        for f, word in names.items():
            r = q["features"][f]
            vs = [r["test"]["cramers_v"], r["robust_old"]["cramers_v"], r["robust_cap"]["median"],
                  r["robust_drop_top"]["cramers_v"]]
            m |= {f"vFour{word}": v2(r["test"]["cramers_v"]), f"vFour{word}Min": v2(min(vs)),
                  f"vFour{word}Max": v2(max(vs)), f"vNaive{word}": v2(r["naive_baseline"]["cramers_v"])}
        for t, word in (("30", "Thirty"), ("90", "Ninety"), ("180", "OneEighty")):
            at = q.get("active_threshold", {}).get(t)
            if at:
                m |= {f"vActive{word}": v2(at["cramers_v"]),
                      **{f"pctActive{word}{g}": pct(at["share_yes"][k])
                         for k, g in (("edited", "Edited"), ("fossil", "Fossil"), ("merge_only", "MergeOnly"))}}
        sh = q["features"]
        top_size = q["definitions"]["levels"]["size_class"][-1]
        m |= {"pctEditedActive": pct(sh["repo_active"]["shares"]["edited"]["yes"], 0),
              "pctFossilActiveFour": pct(sh["repo_active"]["shares"]["fossil"]["yes"], 0),
              "pctEditedLong": pct(sh["size_class"]["shares"]["edited"][top_size], 0),
              "pctFossilLong": pct(sh["size_class"]["shares"]["fossil"][top_size], 0),
              "numLongLines": top_size.replace("≥ ", ""),
              "numCapDraws": i(q["definitions"]["draws"]), "numTopReposOut": i(q["definitions"]["top_repos_left_out"]),
              "numFeaturesFour": i(len(sh)),
              "numShortLines": q["definitions"]["levels"]["size_class"][0].replace("< ", "")}
        # Table IV of the report: shares per group for selected levels (pctFour<Feature><Level><Group>)
        lv = {("creator", "human"): "CreatorHuman", ("creator", "agent"): "CreatorAgent",
              ("created_in_archive_commit", "yes"): "ArchiveYes", ("repo_active", "yes"): "ActiveYes",
              ("size_class", top_size): "SizeLong", ("size_class", q["definitions"]["levels"]["size_class"][0]): "SizeShort",
              ("size_class_creation", top_size): "SizeCreationLong",
              ("size_class_creation", q["definitions"]["levels"]["size_class"][0]): "SizeCreationShort",
              ("repo_authors", "2+"): "AuthorsTwo"}
        for (f, level), word in lv.items():
            if f not in sh:
                continue
            for g, gw in (("edited", "Edited"), ("fossil", "Fossil"), ("merge_only", "MergeOnly")):
                s = sh[f]["shares"].get(g)
                if s is not None and level in s and s[level] == s[level]:   # skip NaN (no merge-only creation size)
                    m[f"pctFour{word}{gw}"] = pct(s[level])
        if "size_creation" in q:   # size at creation (s26 fetch)
            r, sc = sh["size_class_creation"], q["size_creation"]
            vs = [r["test"]["cramers_v"], r["robust_old"]["cramers_v"], r["robust_cap"]["median"],
                  r["robust_drop_top"]["cramers_v"]]
            m |= {"vFourSizeCreation": v2(r["test"]["cramers_v"]), "vFourSizeCreationMin": v2(min(vs)),
                  "vFourSizeCreationMax": v2(max(vs)), "vFourSizeSnapSameSpecs": v2(sc["v_snapshot_same_specs"]),
                  "pctEditedLongCreation": pct(r["shares"]["edited"][top_size], 0),
                  "numEditedFetched": i(sc["edited_fetched"]["k"]),
                  "pctEditedFetched": pct(sc["edited_fetched"]["k"] / sc["edited_fetched"]["n"]),
                  "pctEditedGrew": pct(sc["edited_grew"], 0),
                  "numMedianLinesFossil": i(sc["median_lines"]["fossil"]),
                  "numMedianLinesEditedCreation": i(sc["median_lines"]["edited_creation"]),
                  "numMedianLinesEditedSnapshot": i(sc["median_lines"]["edited_snapshot"]),
                  "numMedianLinesEditedNotFetched": i(sc["median_lines"]["edited_not_fetched_snapshot"]),
                  "numEditedNotFetched": i(sc["edited_fetched"]["n"] - sc["edited_fetched"]["k"]),
                  "pctEditedNotFetched": pct(1 - sc["edited_fetched"]["k"] / sc["edited_fetched"]["n"]),
                  "numValidationFossils": i(sc["validation"]["n"]),
                  "numValidationEqual": i(sc["validation"]["n_lines_equal"])}
    if "sample_history" in n:   # s17_sample_history.py
        q = n["sample_history"]
        pw = lambda r, d=1: r"\textbf{n/a}" if r is None else pct(r["p"], d)
        m |= {"numHistItems": i(q["items"]), "numHistItemsOk": i(q["status"].get("ok", 0)),
              "numHistRepos": i(q["repos"]), "numHistReposOk": i(q["repos_ok"]),
              "pctHistMatchSpecMine": pw(q["spec_commits_match_specmine"]),
              "pctFirstPlaceholderEdited": pw(q["edited_first_has_placeholder"]),
              "pctFixedEdited": pw(q["edited_fixed"]), "numFixed": i(q["edited_fixed"]["k"]),
              "pctFixedAmongFirstPh": pw(q["fixed_among_first_placeholder"]),
              "pctFilledByAgent": pw(q["filled_actor"]["agent"]), "pctFilledByHuman": pw(q["filled_actor"]["human"]),
              "pctFilledInArchiveCommit": pw(q["filled_in_archive_commit"]),
              "pctDriftFossil": pw(q["drift"]["fossil"]), "ciDriftFossil": ci(q["drift"]["fossil"]),
              "pctDriftEdited": pw(q["drift"]["edited"]), "ciDriftEdited": ci(q["drift"]["edited"]),
              "numDriftFossil": i(q["drift"]["fossil"]["n"]), "numDriftEdited": i(q["drift"]["edited"]["n"]),
              "vDrift": v2(q["drift_test"]["cramers_v"]),
              "numDriftLagDays": i(q["drift_definition"]["lag_days"]),
              "numDriftMinAgeDays": i(q["drift_definition"]["min_age_days"]),
              "pctAnyCodeAfterFossil": pw(q["any_code_after_creation"]["fossil"]),
              "pctAnyCodeAfterEdited": pw(q["any_code_after_creation"]["edited"]),
              "numMedCodeAfterLagFossil": i(q["code_commits_after_lag_median"]["fossil"]),
              "numMedCodeAfterLagEdited": i(q["code_commits_after_lag_median"]["edited"]),
              "numHistFailed": i(q["items"] - q["status"].get("ok", 0)),
              "numHistCloneFailed": i(q["status"].get("clone_failed", 0)),
              "numHistShaMissing": i(q["status"].get("snapshot_sha_missing", 0)),
              "numFilledByHuman": i(q["filled_actor"]["human"]["k"]),
              "ciFilledByHuman": ci(q["filled_actor"]["human"])}
    if "targeted_drift_link" in n:   # s27_targeted_drift.py link
        q = n["targeted_drift_link"]
        m |= {"pctLinkedSampleFossil": pct(q["sample_linked"]["fossil"]["p"]),
              "pctLinkedSampleEdited": pct(q["sample_linked"]["edited"]["p"]),
              "pctLinkedPopFossil": pct(q["population_linked"]["fossil"]["p"]),
              "pctLinkedPopEdited": pct(q["population_linked"]["edited"]["p"]),
              "numLinkedPathsMedian": i(q["sample_paths_median"]["fossil"])}
    if "targeted_drift" in n:   # s27_targeted_drift.py summarize
        q = n["targeted_drift"]
        pw = lambda r, d=1: r"\textbf{n/a}" if r is None else pct(r["p"], d)
        m |= {"numTdFossil": i(q["aged_n"]["fossil"]), "numTdEdited": i(q["aged_n"]["edited"]),
              "pctTdFossil": pw(q["drift"]["fossil"]), "ciTdFossil": ci(q["drift"]["fossil"]),
              "pctTdEdited": pw(q["drift"]["edited"]), "ciTdEdited": ci(q["drift"]["edited"]),
              "vTd": r"\textbf{n/a}" if q["drift_test"] is None else v2(q["drift_test"]["cramers_v"]),
              "pctTdRepoDriftFossil": pw(q["repo_drift_same_specs"]["fossil"]),
              "pctTdRepoDriftEdited": pw(q["repo_drift_same_specs"]["edited"]),
              "pctTdGivenRepoFossil": pw(q["drift_given_repo_drift"]["fossil"]),
              "numTdGivenRepoFossil": i(q["drift_given_repo_drift"]["fossil"]["n"]),
              "pctTdGoneFossil": pw(q["all_paths_gone_at_snapshot"]["fossil"]),
              "pctTdGoneEdited": pw(q["all_paths_gone_at_snapshot"]["edited"]),
              "numTdMedCommitsFossil": i(q["linked_commits_after_lag_median_if_drift"]["fossil"])}
    if "rq1_robustness" in n:   # s24_rq1_robustness.py (repository dominance)
        q = n["rq1_robustness"]
        va, pp = q["variants"], lambda x: f"{x:.1f}"
        rci = lambda r: f"[{100 * r['ci_lo']:.1f}, {100 * r['ci_hi']:.1f}]\\%"
        words = {"never_revised": "NeverRevised", "fossil": "Fossil", "placeholder": "Placeholder",
                 "edited": "Edited", "merge_only": "MergeOnly", "placeholder_revised": "PlaceholderRevised"}
        top_pct = va["drop_top_1pct"]
        for key, w in words.items():   # Table II of the report: at most 1 spec per repository
            m[f"pct{w}CapOne"] = pct(va["cap_1"]["shares"][key]["median"])
        m |= {"numSpecsCapOne": i(va["cap_1"]["specs"]), "numSpecsCapThree": i(va["cap_3"]["specs"]),
              "numSpecsDropTopOne": i(va["drop_top_1"]["specs"]),
              "numSpecsDropTopTen": i(va["drop_top_10"]["specs"]),
              "numSpecsDropTopOnePct": i(top_pct["specs"])}
        m |= {"numTopOnePctRepos": i(top_pct["repos_dropped"]), "pctTopOnePctSpecs": pct(top_pct["specs_dropped_share"]),
              "numLargestRepoSpecs": i(q["n"]["largest_repo_specs"]),
              "numRobustCapDraws": i(q["definitions"]["draws"])}
        for key, w in words.items():
            rm = va["repo_mean_all"]["shares"][key]
            m |= {f"pct{w}RepoMean": pct(rm["mean"]), f"ci{w}RepoMean": rci(rm),
                  f"pct{w}CapThree": pct(va["cap_3"]["shares"][key]["median"]),
                  f"pct{w}DropTopTen": pct(va["drop_top_10"]["shares"][key]),
                  f"pct{w}DropTopOnePct": pct(top_pct["shares"][key]),
                  f"ppGapDropTop{w}": pp(q["max_abs_gap_pp_drop_top"][key]),
                  f"ppGapRepoWeight{w}": pp(q["max_abs_gap_pp_repo_weighting"][key])}
        m |= {"ppGapDropTopMax": pp(max(q["max_abs_gap_pp_drop_top"].values()))}
    if "rq1_born_placeholder" in n:   # s25_rq1_born_placeholder.py (RQ1 among specs born with the placeholder)
        q = n["rq1_born_placeholder"]
        x0, x1, r, fx = q["scenarios"]["x0"], q["scenarios"]["x1"], q["r_edited_fixed"], q["fossil_share_x0"]
        m |= {"pctBornFossilUpper": pct(x0["fossil"]), "ciBornFossilUpper": ci(fx),
              "pctBornFossilLower": pct(x1["fossil"]),
              "pctBornKept": pct(x0["kept_through_revision"]), "pctBornKeptLower": pct(x1["kept_through_revision"]),
              "pctBornFixed": pct(x0["fixed"]), "pctBornFixedMax": pct(x1["fixed"]),
              "numBornMin": i(round(x0["born"])), "numBornMax": i(round(x1["born"])),
              "pctBornOfLivingMin": pct(x0["born_share_of_living"]),
              "pctBornOfLivingMax": pct(x1["born_share_of_living"]),
              "pctFixedRateEdited": pct(r["p"]), "ciFixedRateEdited": ci(r),
              "numFixedRateK": i(r["k"]), "numFixedRateN": i(r["n"]),
              "numMergeOnlyNoPh": i(q["counts"]["M0"]),
              "pctBornGivenArchiveCommit": pct(q["checks"]["edited_born_given_archive_commit"]["true"]["p"])}
    if "labels_v2" in n:   # s23_label_analysis.py (codebook v2.0 labels on the 747 coded specs)
        q = n["labels_v2"]
        vci = lambda t: f"[{t['v_boot_lo']:.2f}, {t['v_boot_hi']:.2f}]"
        p2 = lambda x: f"{x:.2f}" if x >= 0.01 else f"{x:.3f}"
        G = {"fossil": "Fossil", "edited": "Edited"}
        m |= {"numLabelFossil": i(q["n"]["fossil"]), "numLabelEdited": i(q["n"]["edited"]),
              "numBootLabels": i(q["definitions"]["bootstrap_b"]), "numPermLabels": i(q["definitions"]["n_perm"])}
        # implementation_extent and body_completeness: versions N and T (human on W001-W060, LLM on the rest)
        for v, cw in (("N", "N"), ("T", "T"), ("llm", "Llm")):
            im, bc = q["implementation_extent"][v], q["body_completeness"][v]
            m |= {f"vImpl{cw}": v2(im["test"]["cramers_v"]), f"ciVImpl{cw}": vci(im["test"]),
                  f"pPermImpl{cw}": p2(im["test"]["p_perm"]),
                  f"vComplete{cw}": v2(bc["test"]["cramers_v"]),
                  f"pctCompleteExceptPurpose{cw}": pct(q["complete_except_purpose"][v]["p"])}
            for g, gw in G.items():
                b = im["binary"]
                m |= {f"pctImplNone{gw}{cw}": pct(b["none"][g]["p"]), f"ciImplNone{gw}{cw}": ci(b["none"][g]),
                      f"pctImplSubstPlus{gw}{cw}": pct(b["substantial_plus"][g]["p"]),
                      f"pctComplete{gw}{cw}": pct(bc["binary"]["complete"][g]["p"]),
                      f"ciComplete{gw}{cw}": ci(bc["binary"]["complete"][g])}
        # requirements_extent: main from the human labels only; sensitivity with the LLM labels added
        for v, cw in (("human_N", "HumanN"), ("human_T", "HumanT"), ("N_plus_llm", "NPlusLlm"),
                      ("T_plus_llm", "TPlusLlm"), ("llm", "Llm")):
            r = q["requirements_extent"][v]
            m |= {f"vReq{cw}": v2(r["test"]["cramers_v"]), f"pPermReq{cw}": p2(r["test"]["p_perm"])}
            for g, gw in G.items():
                m |= {f"pctReqDominant{gw}{cw}": pct(r["binary"]["dominant"][g]["p"], 0 if "Human" in cw else 1)}
        m |= {"numReqHumanFossil": i(q["requirements_extent"]["human_N"]["n"]["fossil"]),
              "numReqHumanEdited": i(q["requirements_extent"]["human_N"]["n"]["edited"])}
        # permutation p-values with their relation sign, e.g. "$= 0.52$" or "$< 0.001$" (the smallest attainable
        # p is 1/(n_perm + 1), so a p below 0.001 is reported as a bound)
        prel = lambda x: "$<$\\,0.001" if x < 0.001 else f"$=$\\,{p2(x)}"
        for v, cw in (("N", "N"), ("T", "T")):
            m |= {f"pRelImpl{cw}": prel(q["implementation_extent"][v]["test"]["p_perm"]),
                  f"pRelComplete{cw}": prel(q["body_completeness"][v]["test"]["p_perm"]),
                  f"pPermComplete{cw}": prel(q["body_completeness"][v]["test"]["p_perm"]).replace("$=$\\,", "")}
            m[f"pPermImplTab{cw}"] = m[f"pRelImpl{cw}"].replace("$=$\\,", "")
    if "v2_test_double" in n:   # s22_v2_test_agreement.py (codebook v2.0, W001-W060)
        q = n["v2_test_double"]
        fd, k2 = q["fields"], lambda x: f"{x:.2f}"
        m |= {"numVtwoTest": i(q["items"]),
              "numVtwoTestFossil": i(q["items_by_group"]["fossil"]),
              "numVtwoTestEdited": i(q["items_by_group"]["edited"])}
        for f, w in (("requirements_extent", "Req"), ("implementation_extent", "Impl"),
                     ("body_completeness", "Complete")):
            a = fd[f]["all"]
            m |= {f"pctVtwoAgree{w}": pct(a["agreement"], 0), f"acVtwo{w}": k2(a["ac1"])}
            if a.get("kappa") and f != "body_completeness":
                m[f"kappaVtwo{w}"] = k2(a["kappa"])
        if "labels_v2" in n:
            m["numLlmOnlyLabels"] = i(sum(n["labels_v2"]["n"].values()) - q["items"])
    if "llm_v2_test" in n:   # s11_llm_label.py evaluate (GLM-5.3, cb3, on W001-W060)
        q = n["llm_v2_test"]
        cr, k2 = q["criterion"], lambda x: f"{x:.2f}"
        for f, w in (("requirements_extent", "Req"), ("implementation_extent", "Impl")):
            c = cr[f]
            m |= {f"kappaLlm{w}": k2(c["mean_kappa_llm"]),
                  f"kappaLlmCtwo{w}": k2(c["kappa_human"] - c["delta"]),
                  f"acLlm{w}Min": k2(min(q["pairs"][p][f]["ac1"] for p in ("llm_vs_nghiep", "llm_vs_tran"))),
                  f"acLlm{w}Max": k2(max(q["pairs"][p][f]["ac1"] for p in ("llm_vs_nghiep", "llm_vs_tran")))}
        m |= {"kappaLlmFloor": k2(cr["implementation_extent"]["floor"]),
              "kappaLlmDelta": k2(cr["implementation_extent"]["delta"]),
              "llmRunDate": "{}-{}-{}".format(q["run"].split("_")[-1][:4], q["run"].split("_")[-1][4:6],
                                              q["run"].split("_")[-1][6:8])}
    if "placeholder_flag" in n:
        p = n["placeholder_flag"]
        m |= {"pctFlagPrecision": pct(p["flag_vs_archive_any"]["precision"]),
              "pctFlagRecall": pct(p["flag_vs_archive_any"]["recall"]),
              "numArchivePlaceholder": i(p["n_archive_any"]),
              "numFlagOnly": i(p["flag_vs_archive_any"]["fp"]),
              "numFossilsArchiveText": i(p["fossils_by_archive_text"]),
              "pctFlagPurposeTbd": pct(p["flag_vs_purpose_tbd"]["precision"]),
              "pctArchivePlaceholderLiving": pct(p["n_archive_any"] / n["headline"]["living"])}
    else:   # not computed yet: render a visible marker instead of a number
        m |= {k: r"\textbf{??}" for k in ("pctFlagPrecision", "pctFlagRecall", "numArchivePlaceholder",
                                            "numFlagOnly", "numFossilsArchiveText", "pctFlagPurposeTbd")}
    return m


def main():
    macros = build(json.loads(NUMBERS.read_text()))
    body = "% Generated by src/make_macros.py from results/numbers.json. Do not edit by hand.\n"
    body += "".join(f"\\newcommand{{\\{k}}}{{{v}\\xspace}}\n" for k, v in sorted(macros.items()))
    for d in ("proposal", "report"):
        if (ROOT / d).is_dir():   # the replication package has no proposal/
            (ROOT / d / "numbers.tex").write_text(body)
    print(f"wrote {len(macros)} macros")


if __name__ == "__main__":
    main()
