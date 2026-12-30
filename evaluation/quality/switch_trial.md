# Java switch transfer regression

This is a separate two-group measurement on familiar classroom material. The
historical suite was seen before. The rules, scorer and tests below were fixed
before opening these source members for this run. The original six-category
result and its protocol stay unchanged.

## Scope and reference

Use only the complete [NIST SARD suite 111](https://samate.nist.gov/SARD/test-suites/111)
Juliet Java 1.3 ZIP identified by the existing loader. Read the ZIP digest, names
and manifest index, select **all 17 cases in 478 and all 17 in 484** in manifest
order and validate every member's prefix before reading source. A different
denominator or archive fails the replay. Only selected Java members are
decompressed in memory. The whole-suite source-line audit in `open_suite` is
deliberately skipped. Line validity is counted for this panel. No target build,
imports, execution, access to external dependencies, or extraction of source.

The two predeclared structural questions follow [CWE-478](https://cwe.mitre.org/data/definitions/478.html),
[CWE-484](https://cwe.mitre.org/data/definitions/484.html) and
[JLS §14.11.3](https://docs.oracle.com/javase/specs/jls/se21/html/jls-14.html#jls-14.11.3).

* For 478, does this switch lack its own default label?
* For 484, can a nonempty colon group continue into the following label on a
  structural path? Ignore empty labels that share the body below. A comment
  adds no statement. An explicit empty statement or empty block is a statement.
  The last group has no successor.

Neither predicate determines intent, input coverage, dynamic feasibility or a
defect. Deliberate fallthrough and exhaustive cases may meet these predicates.
A missing default can also occur on the same switch as a continuation.

## Anchors and fixed comparisons

Run ast-grep once per file via standard input on the original bytes. Use all
Java nodes of kind `switch_expression`, including nested ones. There is no
context, name, value, label, body or annotation filter in the rule. This broad
kind can include newer constructs. The fallthrough comparison requires ordinary
colon groups. Anchors are unique UTF-8 half-open ranges verified against the
scanner's returned text. Duplicates or scanner failure invalidate the run.
Check Tree-sitter independently, retaining scanner-only ranges as unknown
and counting tree-only switches without adding predictions. Use one Inspector
snapshot per case, all files together under neutral names. No path, annotation,
method category or case number is passed as a predicate input.

Record **both** predicates at every anchor before resolving template labels.

* The raw reference keeps every anchor.
* `graph` is the main pre-existing capability. Ask for public `dominance`.
  Require a complete graph and one selected switch block. Read the unique
  default or no-match dispatch edge. Bind immediate dispatch targets to this
  switch's label byte ranges. For each nonempty group, walk from its own
  label through blocks contained in that group only. Test whether a step
  reaches the next label without leaving and re-entering. This also catches
  ordinary branch exits encoded with a branch kind. The `edge` comparison
  additionally requires the final edge to be named `fallthrough`. A missing
  binding withholds the continuation answer.
* `routes` uses `Inspector.at(file, start, end, facts="switch_routes")` at the
  same anchors, with a matching kind `switch-routes`, line and range. Evidence
  about the default requires `defaultComplete` and boolean `hasDefault`.
  Continuations independently require `complete`, one group per source clause
  in order, one matching `switch_label` location per group, matching `empty`
  and boolean `fallsThrough`. A leading empty label takes null, the final group
  takes false. A mismatch leaves the corresponding answer unknown. A comma
  list belongs to a single label. Unsupported forms stay in the panel.

The primary policy `direct` keeps a site for review on yes or unknown in the
case's category. `multi` also retains every same-method multi-site anchor, as
in the old deferral policy. `union` keeps either predicate's yes or unknown,
counting a shared anchor once. `evidence` shows the counterfactual of requiring
yes in the selected category. These are all fixed comparisons. Unknowns
remain visible as site and entry counts, including reviews due only to
unknowns. Any comparison using only yes understates review volume.

## Denominators and output

After projection, reuse `evaluation.cwe.scenarios.scenario_groups` unchanged.
Each recognized concrete entry with its mapped helpers is one row of
`evaluation.cwe.scoring.score`. A `bad` entry is positive and each recognized
good variant is negative. Rows with zero sites stay in the matrix. Missing or
split entries never acquire a label by filename, annotation absence or caller
guess. Count cases with neither entry, one entry, paired entries, absent
syntax, no anchor, unassigned sites and unmarked cases separately. Verify
unique ownership. One entry with any retained site receives one review.

* Report TP, FP, FN, TN, precision, recall, F1, false positive rate, site and
  review counts for raw and each policy, overall and by category, template
  and variant. Undefined ratios are null. Include missed positive entries,
  distinguishing no anchor from removal. Extra sites beyond one in an entry
  are separate from extra locations without line correspondence.
* Count unique (case, member, annotation line) positions, retaining repeats
  and out-of-range counts. The primary line measure follows the earlier
  start-line convention. Only anchors owned by a positive entry can overlap
  an annotation. Separately measure any overlap with the whole line extent
  through the last included byte. This looser view does not localize a
  transition. Credit a covered annotation once even under nested anchors.
  List misses, losses, multiple coverage and marked cases with no hits.
  Extra sites in these views mean assigned sites without a corresponding
  positive annotation. There is no line-level negative ground truth.
* Keep per-case positions, ownership, source hashes, graph and route answer
  digests, normalized decisions, empty-label inventory and unknown positions.
  The panel hash covers inputs, groups, annotations and anchors independently
  of the answers. Compare the panel across engines and require identical
  normalized JSON under reversed case and per-file query order.

## Pre-run lock and reproduction

| Input | SHA-256 |
| --- | --- |
| Juliet Java 1.3 ZIP | `d985f4177c2bcd7b03455a05c1c8f2e755f55c9eb250accd052f05f877347e60` |
| ast-grep 0.51.4 Linux x64 used here | `5ceda19837666c23f196d802402e17d13ce5b1bc9af3a9fb0d6e5cb8f96568b4` |
| Inline Java rule | `c4271897f37965b905b4e5d10f00d28fdbf7cbfa7e963bc154abdd584790f935` |
| Baseline engine using `evaluation.cwe.replay.engine_digest` | `07739fefcf6302751d70d3697bb10f57594f04a60c6ccd62c4d3dff4d224392a` |
| `evaluation/quality/switch_trial.py` | `8b261351c7c9171d426b6ccb9dc5b47d439a8699515dab2c06a60037e785eb96` |
| `tests/test_switch_trial.py` | `700469241ce11811e30a32eb90acc36e0638dafde6ab4ca947723b7d04685748` |
| `evaluation/cwe/suite.py` | `aab6e633f6b14aa1a39bd9c960b15e845dae52cd0e5390bc50325da560ec1398` |
| `evaluation/cwe/scenarios.py` | `7a848ffd8d27c1731c7adc3b5c6f7620030c0437c0fafa1d0c0cb854bd189c53` |
| `evaluation/cwe/scoring.py` | `ad7b29a481bfd58d7639d5d4affc707e73145e3edd2884e5c0c62bf4e068a845` |

Use the repository's pinned Tree-sitter 0.25.2 and tree-sitter-java 0.23.5.
Run the first pair with the baseline engine, and the second with a version
that exposes the new optional fact. Supply the verified ZIP and executable
explicitly. The output files must be new.

```sh
python -B -m unittest discover -s tests -p test_switch_trial.py
python -B -m evaluation.quality.switch_trial "$ZIP" --ast-grep "$SG" --output old.json
python -B -m evaluation.quality.switch_trial "$ZIP" --ast-grep "$SG" --reverse --output old-r.json
cmp old.json old-r.json
python -B -m evaluation.quality.switch_trial "$ZIP" --ast-grep "$SG" --candidate --output new.json
python -B -m evaluation.quality.switch_trial "$ZIP" --ast-grep "$SG" --candidate --reverse --output new-r.json
cmp new.json new-r.json
```
