# Handoff Summary: MSR 2027 Revisions & Pending Sync to Course Report (`report/project.tex`)

**Date:** December 19, 2026  
**Purpose:** Summarize what has already been pushed across the three repositories, what code/figure/macro updates in `FinalProject` are not yet reflected in `report/project.tex` / `report/project.pdf`, and which supervisor (Isabelle) review fixes from the MSR 2027 draft (`../msr2027/msr_submission.tex`) should be backported to the course report.

---

## 1. Repository & GitHub Push Status (as of Dec 19, 2026)

| Repository | Local Path | GitHub Remote | Local `HEAD` | Remote `main` | Status |
|---|---|---|---|---|---|
| **Course Project** | `/mnt/data/Fall26/DevOps/FinalProject` | `https://github.com/nghiepqt/sdd-fossil.git` | `07de87b` | `07de87b` | **Synced & pushed.** Latest commit includes RQ1 figure label updates, RQ4 `active_threshold` (30/90/180d), and `\pctTypePhFreeUnrevised` macros. |
| **Anonymized Replication Package** | `/mnt/data/Fall26/DevOps/openspec-fossils-package` | `https://github.com/nghiepqt/msr27_reppackage.git` | `0f999eb` | `0f999eb` | **Synced as of Dec 17**, but **does not yet include** `FinalProject` commit `07de87b` (RQ1 figure labels & `s16` 90/180d activity check). Re-export if needed. |
| **MSR 2027 Paper Draft** | `/mnt/data/Fall26/DevOps/msr2027` | **None (`git remote -v` is empty)** | `c7f423e` (Dec 17) | **Not pushed** | **NOT on GitHub.** Has no remote configured, and all Dec 18 supervisor-revision files are currently **untracked** locally (`msr_submission.tex`, `msr_submission.pdf`, `msr_extra.bib`, `overleaf_upload_2026-12-18.zip`, `overleaf_upload.zip`, `backup/msr_submission_isabelle_2026-12-18.tex`). |

---

## 2. Updates Already Synced into `FinalProject/report/project.tex`

The following earlier changes are already in `report/project.tex` and `report/project.pdf` (`4caf83c` / `9f14caf`):
- **Targeted code drift (`s27`, commit `c60c782`):** Added targeted path-level drift (`tasks.md` links via `openspec_code_refs`) showing `33.7%` (`[25.0, 43.7]`, `n=95`) of aged fossils with linked paths experienced targeted code drift vs. `59.5%` (`n=84`) of edited specs ($V=0.26$), alongside repository-level drift (`50.6%` vs. `71.5%`).
- **Formatting & docs (`cc9ccf6`, `4caf83c`):** Updated READMEs and hid PDF hyperlink borders (`\hypersetup{hidelinks}`).

---

## 3. Code / Data / Figure Updates Already in `FinalProject` (`07de87b`) Not Yet in `report/project.tex`

Commit `07de87b` updated scripts, figures, `results/numbers.json`, and `report/numbers.tex`, **but `report/project.tex` and `report/project.pdf` have not been updated/recompiled since `4caf83c`**:

1. **Recompile `report/project.pdf` to embed updated RQ1 figures:**
   - `results/figures/rq1_never_revised_by_role.pdf` now labels `changes/` as **`Delta spec (changes/<name>/)`** (was `Change proposal (changes/)`).
   - `results/figures/rq1_living_composition.pdf` now labels the middle bar as **`Merge-only`** (was `Archive merges only`).
   - Simply recompiling `report/project.tex` will pull in both updated PDFs.

2. **Integrate RQ4 repository-activity threshold robustness (`active_threshold` at 30 / 90 / 180 days):**
   - `src/s16_rq4_compare.py` added `active_threshold` checks for 30, 90, and 180 days (on specs $\ge T$ days old; 365 days cannot be tested because the oldest living spec is under 1 year old).
   - Ready-to-use macros already exist in `report/numbers.tex`:
     - **30 days:** `\pctActiveThirtyEdited` (`75.0%`), `\pctActiveThirtyMergeOnly` (`61.6%`), `\pctActiveThirtyFossil` (`52.6%`), `\vActiveThirty` (`0.23`)
     - **90 days:** `\pctActiveNinetyEdited` (`51.3%`), `\pctActiveNinetyMergeOnly` (`41.2%`), `\pctActiveNinetyFossil` (`32.1%`), `\vActiveNinety` (`0.19`)
     - **180 days:** `\pctActiveOneEightyEdited` (`35.3%`), `\pctActiveOneEightyMergeOnly` (`23.3%`), `\pctActiveOneEightyFossil` (`19.7%`), `\vActiveOneEighty` (`0.17`)
   - *Where to add:* Study Design (RQ4 / RQ3 activity definition) and RQ4 Results (`\Cref{tab:rq4}` / `fig:rq4_effects` paragraph).

3. **Optional macro for placeholder-free unrevised share:**
   - `report/numbers.tex` now defines `\pctTypePhFreeUnrevised` (`43.2%`) alongside `\numTypePhFreeUnrevised` (`31,493`), useful in RQ1 when splitting the `62.7%` never-revised share into `19.6%` fossils and `43.2%` placeholder-free unrevised specs.

---

## 4. Supervisor (Isabelle) Review Fixes in `msr2027/msr_submission.tex` Not Yet Backported to `report/project.tex`

The MSR 2027 draft (`../msr2027/msr_submission.tex`, Dec 18) addressed extensive supervisor comments (`\isa{...}` / `\nq{...}` / `\begin{rev}...\end{rev}`). Below are the items that **have not been backported** to `report/project.tex`:

### A. High-Priority Factual Corrections
1. **OpenSpec PR #1671 version & behavior (currently wrong in `report/project.tex`):**
   - `report/project.tex` (footnote on PR #1671) currently states **`v1.12.0`** and implies validation rejects/fails on placeholder text.
   - Checked against OpenSpec release notes in `msr_submission.tex`: PR #1671 shipped in **`v1.11.0`** (August 26, 2026), and `openspec validate` reports a remaining placeholder **as a warning** by default, failing only under `--strict`.
2. **OpenSpec PR #1431 nuance (`v1.7.0`, July 29, 2026):**
   - Clarify that since `v1.7.0`, the archive step uses the delta spec's Purpose **when supplied**; if the delta spec lacks a Purpose, the archive step still writes the TBD placeholder.

### B. Background, Terminology & Methodology Clarifications
3. **Introduce `tasks.md` in Background before using it in `s27`:**
   - Isabelle flagged that `tasks.md` was used in targeted code drift without being introduced earlier. In Background/Introduction, explicitly name the contents of a change folder (`proposal.md`, `design.md`, `tasks.md`, and delta specs).
4. **Clarify `agent` vs. `bot` vs. `human` vs. `archive merge` (Methodology — RQ2):**
   - Isabelle asked how `agent` and `bot` are distinguished. `msr_submission.tex` (Step 4) cleanly separates:
     - *archive merges* as their own class (the archive step writes them regardless of who commits),
     - *agent* (`Co-authored-by` trailer, author login/name matching known agents, or `"agent"` in author name),
     - *bot* (GitHub bot account type or `[bot]` suffix, e.g., Dependabot, `github-actions[bot]`),
     - *human* (all other commits, making agent shares lower bounds).
5. **Justify the 30-day repository activity window (Methodology — RQ3/RQ4):**
   - Distinguish "pushed $\ge 30$ days after spec creation" from 1-year project-abandonment thresholds in the literature (`avelino2019`, `coelho2017`), noting that the oldest living spec is $< 1$ year old and pairing with the 90-day and 180-day checks.
6. **Justify the three content-coding dimensions (Methodology — Coding):**
   - Isabelle asked *"why these three? cite a support from literature"*. `msr_submission.tex` (Step 7) notes that the pilot rejected SpecMine's kind-of-work taxonomy and cites literature support for each of the three dimensions (requirements extent, implementation extent, body completeness).
7. **Terminology consistency:**
   - Consistently use *delta spec* (never *change proposal* for the spec file), *placeholder-free unrevised* (or keep `never_no_placeholder` clearly defined), *edited*, and *archive step* (instead of *"the tool"* or *"bot"*).

### C. Structural / RQ Notes & Extra Bibliography Entries
8. **RQ alignment (for awareness — course report keeps 4 RQs):**
   - In the 4-page MSR draft, Isabelle asked to move the archive-merge share to RQ2 ("who revises") and repo fossil clustering + day-90 creation-type edit rates to RQ3 ("what distinguishes fossils"), merging course-report RQ3 & RQ4 into MSR RQ3.
   - Because the course report (`report/project.tex`) has a 4-RQ structure (RQ1–RQ4) with `AGENTS.md` / proposal alignment, **decide intentionally** whether to keep RQ1–RQ4 as-is or move any sub-findings (e.g., archive-merge share or day-90 creation-type rates).
9. **Extra BibTeX entries available in `../msr2027/msr_extra.bib`:**
   - `avelino2019`, `coelho2017` (project abandonment), `chidambaram2024`, `li2026_aidev` (bot vs. agent distinction), `horikawa2026`, `liu2026_aidebt`, `robbes2026` (agent commit attribution), `binamungu2018`, `binamungu2020`, `frattini2023`, `ahmed2025`, `calderon2025`, `ralph2020_standards`, `watanabe2026`, `nakamura2026`, `demichele2026`, `hill2026`. *(Note: verify exact metadata/DOIs before adding to `report/project.bib`.)*

---

## 5. Concrete Handoff Checklist for Next Steps

1. **Sync `FinalProject/report/project.tex`:**
   - [ ] Fix PR #1671 version (`v1.11.0`, warning by default, fails only under `--strict`) and PR #1431 wording.
   - [ ] Introduce `tasks.md` in Background/Introduction before `s27` targeted drift.
   - [ ] Add RQ4 `active_threshold` (90d / 180d) robustness numbers using the new macros in `report/numbers.tex`, and optionally `\pctTypePhFreeUnrevised` (`43.2%`) in RQ1.
   - [ ] Port any desired Methodology clarifications (`agent` vs. `bot`, 30d activity rationale, coding-dimension citations) and BibTeX entries from `../msr2027/msr_extra.bib`.
   - [ ] Recompile `report/project.pdf` (ensuring updated RQ1 figures are embedded and page count stays 8–10 pages), then commit & push to `sdd-fossil` (`main`).
2. **Push `msr2027` to GitHub (if collaborating via GitHub):**
   - [ ] In `/mnt/data/Fall26/DevOps/msr2027`, add a remote (`git remote add origin <url>`), review & commit the Dec 18 untracked files (`msr_submission.tex`, `msr_submission.pdf`, `msr_extra.bib`, `backup/`, etc.), and `git push -u origin main`.
3. **Re-export `openspec-fossils-package` (if needed):**
   - [ ] Re-run export from `FinalProject` (`07de87b`) so `msr27_reppackage` includes the updated `s12` figure labels and `s16` 90/180d activity check.
