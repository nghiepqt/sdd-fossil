# Rule 4a calibration (codebook v1 → v2)

Prepared by `src/s18_calibration.py` (fixed seed). It contains no labels: the coders fill every label column.

## Why

On the 200 double-coded specs, `implementation_extent` agreed on 34% (κ 0.09). The gap is one-sided: Coder 1 (`N`) rated
lower than Coder 2 (`T`) on 97 specs and higher on 35, mostly Coder 2 `substantial`/`dominant` vs Coder 1 `none`/`incidental`. A gap in
one direction points to the two coders applying Rule 4/4a differently, not to random reading errors. The same
direction appeared in the three small LLMs, which read every SHALL or THEN line as a requirement. Collapsing the
scale to two levels does not fix it (κ about 0.23), so the rule itself needs sharper wording.

## Material

| File | Content |
|---|---|
| `selection.csv` | 10 specs of at most 60 body lines: 8 where Coder 2 (`T`) rated implementation at least 2 levels above Coder 1 (`N`), 2 where Coder 1 (`N`) rated it at least 2 levels above Coder 2 (`T`). |
| `items/<id>.md` | The spec with its Rule 3 body lines numbered, both coders' labels and notes. `!` marks a line that names a code element (backticks, file path, CamelCase or snake_case name, a call like `f()`, a code block). It is a prompt for discussion, not a label. |
| `line_sheet.csv` | One row per body line (299 lines, 139 with a signal): `label_T`, `label_N`, `label_agreed` (requirement / implementation / neither) and `rule_note`, all empty. |
| `decisions.md` | The decision log the session fills in. |

## Steps

1. **Before the session, alone (about 25 minutes each).** Fill your own column of `line_sheet.csv` (`label_T` or
   `label_N`) with Rule 4 and 4a, without looking at the other column. Code the lines, not the spec: the shares
   and the extent follow from the line labels.
2. **Session (about 45 minutes).** Sort `line_sheet.csv` by item and line, show the lines where `label_T` and
   `label_N` differ, and go through them item by item. For each disagreement:
   - agree on `label_agreed`;
   - when the reason is general, write it in `decisions.md` as a rule with one example line from the item and
     the rule it changes or adds (e.g. "4a-3");
   - when you cannot agree, write the line in `decisions.md` under "Open" and move on.
3. **After the session.** Turn `decisions.md` into codebook v2 in `labels/README.md` (new rules with their
   examples), and freeze it with the date.
4. **Check on new specs.** Both coders code 40 specs they have never seen, drawn with a fixed seed from the
   `llm_only` part of the sample, independently with codebook v2. κ on those 40 is the reliability of v2. The 10
   calibration specs and the 200 double-coded ones must not be used for this, because v2 was written from them.

## Questions the session should settle

- A SHALL or THEN line that names an internal class, function, store or field: when is it still a requirement
  (Rule 4a black-box test), and which words decide it? `items/D013.md` lines 1–10 are a typical case.
- A scenario step that calls a function (`WHEN switchToBinding() is called`): is the call an input a tester can
  make (requirement) or an internal step (implementation)?
- Named state values and keys (`'empire'`, `productionSource`): observable output or internal state?
- Lines that are neither (glossary, references, notes): when do they count as "neither"?
- Counting: with line labels, the share is computed, not estimated. Does Rule 3 then need any change (for
  example the floor rule or the dedicated-section rule)?
