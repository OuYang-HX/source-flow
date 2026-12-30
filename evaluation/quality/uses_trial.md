# Local writes on public classroom inputs

## Registered question and scope

After a selected Java local write completes, does its value have a direct
read before overwrite, method exit or a read-free cycle? A `must` covers all
modeled continuations, a `never` covers none and a `may` has both outcomes.
The old facts use different path and feasibility assumptions. The comparison
retains those differences and all abstentions. No recommendation about
removing a statement follows. [CWE-563](https://cwe.mitre.org/data/definitions/563.html)
motivates the question. All examples are synthetic teaching material. No source
is imported, executed or compiled.

These upstream releases and earlier comparisons were already known. This is
a transfer regression, with new local_uses responses sealed after selection
and labeling. It does not extend the original six-category score. A
pre-existing public rule expectation, a queue decision and a manually
derived first-read event are distinct observations.

## SARD syntax inventory and eligibility

Take the entire [SARD 111](https://samate.nist.gov/SARD/test-suites/111)
Juliet Java 1.3 manifest group 563, **218 cases, 250 Java members and 426
line annotations**. Require the ZIP digest in the original loader and the
same inventory counts. Index names and manifest first. Read source only
after validating that every selected member is Java in that group.
Reuse the two original [local-write selectors](../cwe/store_trial.py)
unchanged, with the package check and byte validation from
[syntax_trial](../cwe/syntax_trial.py). Send each file to ast-grep 0.51.4
via standard input. The selectors cover initialized locals and simple
standalone direct assignments after a matching declaration. Neither calls
nor test names are selectors.

Use the pre-existing paired template mapping. Count all recognized `bad`
and good variant entries, including entries without any anchor, once per
scenario across helpers. Keep unpaired cases and unassigned sites in the
inventory. The syntax counts are checked against the original grader.
Do not turn an unlabeled item into a negative.

Only complete, closed classroom methods are eligible for the analyzer.
Retain every raw anchor, including excluded ones, in the selection ledger.
An admitted method has a primitive or void return, at most 2,048 bytes and
1,024 syntax nodes. The parameter list and **entire body** must fit the
existing [PMD classroom grammar](public_java_writes.py). Explicitly reject
calls, object creation, division and remainder. Reject indirect storage,
unbound names, complex and duplicate bindings through the same grammar and
binding checks. Never analyze a shortened block from a rejected method.
For an eligible method, put the unchanged parameters and body in a neutral
class with an ordinary method name. Mask comments with syntax-preserving
whitespace, revalidate the selected name by exact byte offset and keep the
manifest coordinates separately. The analyzer sees no package, caller,
unrelated method or annotation. Filtered methods and missing selections
are reported independently of analyzer refusals.

A strict location match requires one original diagnostic and one original
selected identifier on the same one-based line in the same member and
paired positive entry. Count repeats, no anchors, ambiguous anchors,
out-of-scope sites and out-of-entry marks as such. Extra sites on
unmarked lines or outside the positive entry are separately counted.
These sites do not have independent negative position labels.

## Predeclared fallback and independent event table

If either a uniquely located eligible positive write or an eligible negative
entry write is absent, also replay the previously frozen
[PMD 7.19.0 UnusedAssignment inventory](public_java_writes.md). This gate
depends only on syntax, binding eligibility and published labels. Do not
choose the panel according to a prediction. Preserve the pinned fixture,
license and selection digests. No original test source is included here.

Of 169 original PMD cases, 168 are active. The prior screening admits
11 cases with 8 positive counts and 3 zero counts. They contribute 9
diagnostics, 5 supplied lines, 14 case/write pairs, 9 distinct neutral inputs
and **12 distinct selected writes**. Three admitted cases have no explicit
write. Keep all options and ground truth as published, including cases where
the same neutral input has different expected counts. Only a uniquely
paired line can count as a location comparison. A missing line earns no
localization credit.

The supplemental hand labels in `_EVENTS` refer to the ordinal in the
digest-sorted list of neutral inputs. Derive each event directly from the
local syntax using [JLS §15.7](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.7),
[§15.14.2](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.14.2),
[§15.15.1](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.15.1)
and [§15.26](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.26).
Both update forms and compound assignments fetch the prior value before
writing. A plain assignment to a slot can overwrite without reading it.
For a reassigned parameter, select the explicit later write. The value at
method entry is outside this selector. Each identifier here is one byte,
with zero-based UTF-8 start offsets and exclusive ends. The event inventory
is 7 reads, 1 overwrite and 4 exits. The cases with no explicit writes
remain in the rule comparison. No mixed-path, cycle or broad branch claim
can be made from this event inventory.

| Neutral input | Selected writes in order | First event in the same order |
| --- | --- | --- |
| 3 | 48, 61, 74 | Read 61, read 74, exit |
| 5 | 48, 63, 76 | Read 63, read 76, exit |
| 6 | 48, 61 | Overwrite 61, read 78 |
| 7 | 56, 71 | Read 71, exit |
| 8 | 44 | Read 66 |
| 9 | 48 | Exit |

## Queries and scoring

Issue independent public `Inspector.at` queries on the destination
identifier for `obligations`, `uses`, `use_paths`, `local_uses` and
the supporting `ir,reaching`. Use one fresh Inspector per distinct request
and fact. Repeat immediately and reverse both query and fact order in a
fresh process. Preserve first answers, repeats and errors before scoring.
Time construction, first query and repeat separately. No timing enters
the stable score.

Require a matching selected definition, status and evidence direction.
For obligations, join first reads via reaching IDs and infer an overwrite
location only for a unique same-slot definition in the specified block.
The new fact must also carry assumptions and consistent declaration,
definition, first-read and overwrite coordinates and IR links. Require
empty directional evidence on a new-fact refusal. Compare the independent
event multisets and report new or lost full proofs against the union of
previous direction-and-event matches. The external line and count labels
cannot independently certify these additional events.

| Queue | Keep a location for review |
| --- | --- |
| raw | Every selector hit |
| retain | Every hit except a complete, anchored must-read |
| multi | As retain, plus all hits in entries with multiple positions |
| never | Only a complete anchored never-read, as an evidence-only diagnostic |

The primary queue is `retain`. Errors, conflicting repeats, malformed
locations, unknowns, mixed paths and excluded anchors stay there. TP, FP,
FN and TN count positive and negative **entries routed for review** or
left out of the queue. One retained position routes the entry. Distinguish
unanchored positives from positives lost by filtering. Queue TN includes
entries with no applicable location and cannot be read as proof of use.
The `never` queue would omit unresolved cases. For the PMD comparison,
separately report explicit signals, all-must cases, no-write cases and
unresolved cases using the original expectation scorer. Never equate a
zero PMD count with a must-read event.

## Locks and reproduction

The input and scoring lock is created before any public fixture query.
Compilation, fixture execution and upstream tooling are unnecessary.
Use the existing [PMD material and license](public_java_writes.md), the
verified ZIP and fresh output names.

| Artifact | SHA-256 |
| --- | --- |
| Evaluation script | `08c4563b9c44264ec758f3b117fdcbd29a2242b125dea7314094a2d07d375abd` |
| Synthetic tests | `7eb6438580387cdd377ce4347c81c601c08003c023eeda54604d8c13de2777a6` |
| ZIP | `d985f4177c2bcd7b03455a05c1c8f2e755f55c9eb250accd052f05f877347e60` |
| Original write rules | `9f73813e91b4675649c97dc5fc9d0e79c497b45b3885b88d2c2c2ded578f8863` |
| Original PMD protocol | `09461f9463fae0bd06a478de9383516cc647934705d1ef8e91a3bcb405502d58` |
| Hand event inventory | `860d43034346e4cb9ec0f5279a01c657056bf38deb1cebd8bf5fcaf86a525851` |
| Candidate engine | `b93c403522713bf1df3c4416c27c50ba79807edf4ca8316bc7d29eefe8c98e90` |

```sh
python -B -m unittest discover -s tests -p test_uses_trial.py
python -B -m evaluation.quality.uses_trial freeze "$ZIP" --ast-grep "$SG" --fixtures "$PMD_FIXTURES" --lock lock.json
python -B -m evaluation.quality.uses_trial run "$ZIP" --ast-grep "$SG" --fixtures "$PMD_FIXTURES" --lock lock.json --output first
python -B -m evaluation.quality.uses_trial run "$ZIP" --ast-grep "$SG" --fixtures "$PMD_FIXTURES" --lock lock.json --output reverse --reverse
cmp first/answers.json reverse/answers.json
cmp first/score.json reverse/score.json
```

## Frozen replay results

The protocol prefix ends at the preceding code fence and its newline.
Its SHA-256 is `84aabf598b118d890d0d2e49a2785f12c57461b6a85ac5af9ba74396808fd1e4`.
Both orders reproduced identical first-answer and score files. Every immediate
repeat agreed. All eight synthetic protocol checks passed.

| Record | SHA-256 |
| --- | --- |
| `lock.json` | `b92891ec73f6dae06d3e65db411b58445fae97e81610705706b77453534fe64e` |
| SARD selection and label inventory | `ebf7629e0e0900c3b6d7f42abd7e1caff0f5944eaffe5c0d1e27b55aa7c1e8bc` |
| All neutral queries | `80c3a42b33eb53d500c2c2a589d8032031b7aaea75eaf25b5b6c217c472f7e33` |
| `answers.json` | `9b263dcb93cdd18aa84305e2a7b4717025cead08171432079354eb478831bafd` |
| `score.json` | `f6b321da7f7b53a3ef2d0ea23bc98ffa3d64be4246f2759456a0c07f930a66dc` |

### SARD coverage and queue

There were 214 paired cases, 4 unpaired, 214 positive entries and 494
negative entries. The original selector supplied 1,156 positions. The
first exclusion was a call or construction in the same method for 1,110,
another grammar boundary for 24 and unresolved or external names for 8.
Only 14 eligible positions remained. All belonged to positive scenarios.
**None corresponded to an original marked line.** Of 426 annotations,
302 had no selector anchor and 124 had only an excluded anchor. This
precludes a strict positive/negative comparison of the new fact using
SARD labels. It also activated the predeclared PMD fallback.

| SARD review queue | Positions | TP | FP | FN | TN |
| --- | ---: | ---: | ---: | ---: | ---: |
| Raw, and local_uses retain or multi | 1156 | 152 | 492 | 62 | 2 |
| Each previous fact, retain | 1152 | 150 | 492 | 64 | 2 |
| Each previous fact, multi | 1154 | 150 | 492 | 64 | 2 |
| obligations, never | 10 | 10 | 0 | 204 | 494 |
| uses or use_paths, never | 5 | 5 | 0 | 209 | 494 |
| local_uses, never | 0 | 0 | 0 | 214 | 494 |

The prior facts all remove four must-reads in retain, losing two original
positive reviews (manifest ordinals 20868 and 20885). The writes are loop
counter initializations with a direct read in the loop condition. These
reads are unrelated to the annotated positions. In contrast, local_uses
returns 14 unknowns and therefore saves no reviews here. Its reasons split
into loop condition requirements (6), plain scalar type requirements (4)
and an initialized local requirement (4). There is no negative-entry
coverage among those 14 observations.

### Separate event check for admitted SARD writes

After the scope inventory and **before** the first public prediction,
the 14 eligible writes also received manual event labels from anonymized
syntax. This supplemental panel leaves the frozen queue and line scores
unchanged. Four loop-counter writes have an immediate first read at the
test. The other ten assignments have no subsequent read of that slot.
Their continuations reach exit. For two of those assignments a following
counted loop also supplies a structural unread cycle, since its nonliteral
condition can take either edge under the specified abstraction.

| Query | Correct directions | Exact event sets | Unknown |
| --- | ---: | ---: | ---: |
| obligations | 14 | 14 | 0 |
| uses | 9 | 9 | 5 |
| use_paths | 9 | 9 | 5 |
| local_uses | 0 | 0 | 14 |

This is a loss of 14 event sets relative to the old union on this narrow
panel. No incorrect definite answer was observed. The following optional
cross-check rebuilds the separate hand table from the neutral selection
order and grades the sealed answers without new analyzer queries. It uses
the same environment variables as above, exported for Python.
The expected result digest is
`754433e33339c74d714b7029f96ffbf82301716817e241043263242eb3624927`.

```python
import json
import os
from pathlib import Path
from evaluation.quality import uses_trial as t

panel = t.register(os.environ["ZIP"], os.environ["SG"], os.environ["PMD_FIXTURES"])
lock, requests, _, _, lint = panel
assert t.encode(lock) == Path("lock.json").read_bytes()
answers = json.loads(Path("first/answers.json").read_bytes())
assert answers["queries"] == t.digest(requests)
keys = sorted(requests.keys() - lint.keys())
assert len(keys) == 14
# Row numbers are one-based positions in the sorted query list.
reads = {6: (7, 199), 8: (8, 159), 11: (8, 161), 12: (7, 198)}
declarations = {122: 40, 123: 41}
labels = {}
for i, key in enumerate(keys, 1):
    q = requests[key]
    a, b = q["span"]
    definition = dict(line=q["line"], byteOffset=dict(start=a, end=b))
    if i in reads:
        declaration = definition
        first, ends = [t._point(*reads[i])], []
    else:
        d = declarations[a]
        declaration = dict(line=2, byteOffset=dict(start=d, end=d + 4))
        first, ends = [], [dict(kind="exit")]
        if i in (5, 7):
            ends.append(dict(kind="cycle"))
    labels[key] = dict(status="must" if first else "never", declaration=declaration,
                       definition=definition, definitionKind="assignment", firstUses=first, stops=ends)
assert t.digest(labels) == "2f171cd5f1e18fec7d33f2e18a9db015a1dda611067adc30a708a46ce8464b38"
raw = answers["results"]
scores = {f: {k: t._grade(f, requests[k], raw[f][k], raw["ir,reaching"][k], labels[k])
              for k in keys} for f in t.FACTS}
print(t.digest(dict(labels=t.digest(labels), scores=scores)))
```

### PMD expectations and hand labels

All four queries give a never-read signal on five of eight positive cases
and one of three zero-count cases. Of nine positive diagnostic occurrences,
four were uniquely paired to a write and all four received never. One
supplied line had no explicit write and four diagnostics lacked lines.
The additional signal in case 4 occurs on the same neutral input as case 5
with a different unused-variable setting. The remaining positive cases
include a no-write case and two configurations of one parameter example.

| PMD review queue | Positions | TP | FP | FN | TN |
| --- | ---: | ---: | ---: | ---: | ---: |
| Raw, and multi except obligations | 14 | 7 | 1 | 1 | 2 |
| obligations, multi | 12 | 5 | 1 | 3 | 2 |
| retain except obligations | 8 | 7 | 1 | 1 | 2 |
| obligations retain, and all never queues | 6 | 5 | 1 | 3 | 2 |

| Unique PMD writes | Must | Never | Unknown | Correct directions | Exact event sets |
| --- | ---: | ---: | ---: | ---: | ---: |
| obligations | 7 | 5 | 0 | 12 | 12 |
| uses | 6 | 5 | 1 | 11 | 10 |
| use_paths | 6 | 5 | 1 | 11 | 10 |
| local_uses | 6 | 5 | 1 | 11 | 11 |

The prior Java-specific results refer to the overwrite by block and
definition but omit its direct byte range. The registered projection adds
position joins only for obligations. The new query returns the exact
overwrite site. Its only unresolved write is the reassigned parameter
shared by cases 126 and 127. All eleven complete new answers pass the
declaration, graph ID and position checks. Compared with the prior union
this leaves one missing proof and no new proof.

### Measurement cost

The complete run took 1.969 s in the first order and 2.124 s in reverse
on one CPU, including ZIP validation, syntax inventory, repeated calls
and scoring. For all 26 unique requests, local_uses first queries totaled
7.187 ms and 43.869 ms respectively. Same-instance repeats totaled
0.360 ms and 0.432 ms. Lazy imports make the order difference substantial.
These observations do not support a speed ranking.
