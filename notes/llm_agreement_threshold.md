# Acceptance threshold for LLM labels (RQ2b)

Note written 2026-12-05. Status: **decided 2026-12-05** (proposal below with δ = 0.10), before any LLM run on the v2 test set (W001–W060). Recorded in `labels/llm/README.md` and implemented in `src/s11_llm_label.py` (`evaluate`, `criterion`).

## Situation

- Human agreement on W001–W060 with codebook v2.0 (`labels/v2_test/README.md`): κ N–T = 0.77 (requirements_extent), 0.71 (implementation_extent). Bootstrap 95% CI 0.56–0.95 and 0.56–0.84.
- Current criterion (`labels/llm/README.md`): mean of κ LLM–N and κ LLM–T ≥ max(κ N–T, 0.60). With the new human κ this means ≥ 0.77 and ≥ 0.71.
- AGENTS.md (Section 7.2, Step 6) asks only for a target κ ≥ 0.6. The "≥ human κ" part was added by the team.
- Indicative only: GLM-5.3 with the cb2 prompt on the 20 trial specs reached a mean κ of 0.58 (requirements) and 0.42 (implementation). That was an earlier codebook draft and prompt.

## What the literature says

1. **Fixed κ bands.** Landis & Koch [1] call 0.41–0.60 "moderate" and 0.61–0.80 "substantial". Their bands are not based on evidence, and their use is debated [2]. McHugh [3] calls Cohen's scale too lenient and says "any kappa below 0.60 indicates inadequate agreement among the raters". Krippendorff's rule for α (≥ 0.800 reliable, 0.667–0.800 tentative conclusions only) is the most conservative of these; we have it only from secondary sources [2][4]. → **0.60 is a defensible floor.** Values below it are hard to defend in a report.
2. **LLM against humans, not against a fixed bar.** Ahmed et al. [5] (SE artefacts, 10 annotation tasks) compare human–model agreement with human–human agreement (Krippendorff's α). Their view is that some human ratings can be replaced where the two are similar. On most tasks human–model agreement was a little below human–human (e.g. operations 0.67 vs 0.74, effects 0.64 vs 0.71), and it failed on causality and static analysis warnings. They also report that agreement between models predicts agreement between humans and models. In the paper's own framing, LLMs reduce human effort rather than replace humans. → **"close to the humans" is the accepted standard; "equal to or better than the humans" is stricter than the SE precedent.**
3. **Explicit margin.** Calderon et al. [6] (alternative annotator test) let the LLM fall short of the humans by a margin ε that reflects the cost of human annotation: ε = 0.2 for experts, 0.15 for skilled annotators, 0.1 for crowd workers. They say to use ε ≤ 0.1 when human agreement is low. Their ε applies to their "advantage probability", not to κ, so it is a precedent for having a margin, not a κ value to copy. Their test needs at least three human annotators and 50–100 items. **We have two coders, so we cannot run the alt-test as published**: this is a limitation to state.
4. **Valid inference despite LLM errors.** LLM labels used directly in a downstream estimate give biased estimates and invalid confidence intervals, even at 80–90% accuracy [7]. Design-based supervised learning [7] and prediction-powered inference [8] combine the LLM labels for all items with human labels for a random subset, and give valid confidence intervals. Better LLM labels give narrower intervals. → With these, the threshold matters less: a weaker LLM costs precision, not validity.

## Criterion (decided 2026-12-05)

Per extent, accept the LLM labels if all of the following hold:

| # | Condition | Value now | Source |
|---|---|---|---|
| C1 | mean κ (LLM–N, LLM–T) ≥ 0.60 | 0.60 | AGENTS.md; [1][3] |
| C2 | mean κ (LLM–N, LLM–T) ≥ κ N–T − δ, with δ = 0.10 | 0.67 / 0.61 | margin as in [5][6] |
| C3 | the LLM's share of each level differs from the coders' mean share by ≤ 10 points | — | no systematic bias |
| C4 | the LLM's agreement with the coders differs by ≤ 0.15 between fossil and edited items | — | no group-dependent error |

Choices that the team must make and justify:
- δ = 0.10 is the stricter of Calderon's values (they reserve larger margins for expert annotators). δ = 0.15 would give 0.62 / 0.60.
- C3 and C4 thresholds are our own; no paper gives them.

Whatever happens:
- Main results on the extents come from the 60 human-labelled specs. LLM labels for the remaining specs are an extension, reported with the criterion and the κ actually reached.
- If the LLM labels are used for proportions or fossil-vs-edited differences, also report a PPI/DSL estimate [7][8] that uses W001–W060 as the human-labelled subset. Check first that W001–W060 can count as a random subset of the population being estimated (they were drawn at random within each group, one per repository).
- Tune prompts and models on the 20 trial specs (V01–V20) only. Run the chosen setup on W001–W060 once. If several setups are compared on W, say so.
- Threats to validity: κ on 60 items has a CI of about ±0.15. Two coders only (no alt-test). Thresholds are conventions, not empirical cut-offs.

## References

Verification: [1], [5], [6], [7], [8] were checked against the paper or its official page; [3] against the journal's full text; [2] and [4] are secondary sources. Check [5]'s venue and pages before citing.

[1] J. R. Landis and G. G. Koch, "The measurement of observer agreement for categorical data," *Biometrics*, vol. 33, no. 1, pp. 159–174, 1977.

[2] K. A. Hallgren, "Computing inter-rater reliability for observational data: An overview and tutorial," *Tutorials in Quantitative Methods for Psychology*, vol. 8, no. 1, pp. 23–34, 2012, doi: 10.20982/tqmp.08.1.p023.

[3] M. L. McHugh, "Interrater reliability: the kappa statistic," *Biochemia Medica*, vol. 22, no. 3, pp. 276–282, 2012, doi: 10.11613/BM.2012.031.

[4] K. Krippendorff, *Content Analysis: An Introduction to Its Methodology*, 2nd ed. Sage, 2004, pp. 241–243 (thresholds for α; cited via [2] and Wikipedia, not read).

[5] T. Ahmed, P. Devanbu, C. Treude, and M. Pradel, "Can LLMs replace manual annotation of software engineering artifacts?" in *Proc. IEEE/ACM 22nd Int. Conf. Mining Software Repositories (MSR)*, Ottawa, Canada, 2025. arXiv:2408.05534. (Venue from a repository listing; the arXiv page does not state it.)

[6] N. Calderon, R. Reichart, and R. Dror, "The alternative annotator test for LLM-as-a-judge: How to statistically justify replacing human annotators with LLMs," in *Proc. 63rd Annu. Meeting Assoc. Comput. Linguistics (ACL), Vol. 1: Long Papers*, Vienna, Austria, 2025, pp. 16051–16081, doi: 10.18653/v1/2025.acl-long.782.

[7] N. Egami, M. Hinck, B. M. Stewart, and H. Wei, "Using imperfect surrogates for downstream inference: Design-based supervised learning for social science applications of large language models," in *Advances in Neural Information Processing Systems 36 (NeurIPS)*, 2023. arXiv:2306.04746.

[8] A. N. Angelopoulos, S. Bates, C. Fannjiang, M. I. Jordan, and T. Zrnic, "Prediction-powered inference," *Science*, vol. 382, no. 6671, pp. 669–674, 2023. arXiv:2301.09633. (Journal details from memory; the arXiv page was checked.)
