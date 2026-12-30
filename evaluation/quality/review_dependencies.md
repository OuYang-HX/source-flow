# Cross-file review and full recomputation

## Registered design

These hand-authored drawing exercises measure whether a review after an edit
matches complete queries of both versions. A second, independent question
asks whether the selected caller has the expected value and evidence. No
source string is imported, built or run. The protocol uses complete in-memory
snapshots, one process, one thread of review work and no persistent cache.

The existing review implementation already refreshes a changed name-resolution
group. File membership, parse failures and changed languages also invalidate
group reuse. Within a changed group, local unit facts may survive a change
confined to other function bodies. The direct-edge case in
`review_reuse._recheck` re-resolves a single call to an unchanged stationary
leaf and checks the reported target. A matched caller body alone gives no
such guarantee. Failed lookups and nonlocal scalar evidence need new queries.
`review._Maps` compares each cited external range using its own source.
Optional disk caching is separate. Its key covers all supplied sources and
its accepted payloads exclude external calls. This panel exercises the
in-memory path only.

### Inputs

Use three layouts per change. One uses Java static calls, one uses Python
named imports and one uses a TypeScript caller importing a JavaScript module.
In each layout, a different file defines a same-named helper. The arithmetic
cases select the whole caller or its first call to `lift(6)`. A two-site
case also calls `lift(4)` in the caller. A chain calls a second helper in
another file. The string cases instead select an imported caption constant.

There are 28 arithmetic and three string changes per layout, or 93 pairs of
source maps. Edits include a value-preserving rewrite, different guard and
branch edits, a moved target, different line and byte offsets, a renamed
parameter, changed and missing bindings, added and removed files or callers,
unrelated same-name and unrelated language changes. Unknown helper bodies
and unresolved imports must remain visible. The formulas, substitutions,
locations and values are independent of the review implementation.

Each arithmetic pair has the following seven profiles. Omit the head-only
profile for a deleted caller because there is no head record to project.
The other profiles still include that removal. Each string pair has both
explicit paired and head-only records with the default string analysis.
This gives 603 reviews. Repeated queries of one edit are correlated.

| Profile | Selection | Requested facts | Primary check |
| --- | --- | --- | --- |
| structure | All units | Default | Report equivalence and caller location |
| direct | All units | interproc | Call results and edges |
| combined | All units | parameters, interproc, aliases | Call results and edges |
| scalar | All units | state | Return value and call evidence |
| extended | All units | state, callers, dependencies | Return value and call evidence |
| paired | Same call supplied on both available sides | state | Expression value and call evidence |
| mapped | Head call projected onto the base | state | Expression value and call evidence |

### Controls and scoring

1. Freeze the source maps, byte selections, decisions, work expectations and
   script before observing the engine. Fingerprint the engine for each run.
   The protocol can compare different versions without requiring a specific
   engine hash.
2. For the full control, temporarily replace `Evaluator.updated` with fresh
   construction and `review._evaluate_pair` with separate `_evaluate` calls
   on every selected unit or record. Require the exact site counts and
   independent evaluators. Keep ordinary pairing, output formatting and
   analysis algorithms identical. The control tests incremental consistency.
   Defects common to both computations require separate labels.
3. Observe the unmodified incremental decision logic and record each pending
   head range immediately before fact evaluation. Include values in both
   serializations. Require identical full JSON reports, including coordinates,
   scope, reasons, statuses, extra file units, and incomplete results.
   Log all exceptions, unmatched records and differing reports. Keep the
   first responses even when subsequent measurements disagree.
4. Independently validate caller presence, file, line, half-open UTF-8 span,
   and changed files. On complete answers, compare ordered call values or
   the exact scalar, and both endpoints of every direct or transitive edge.
   For scalar state, compare sets of call and callee positions since repeated
   targets share a location. For strings, require the declaration literal's
   source position in the proof. A required unknown with a complete result
   is an overclaim. A missing expected value is unresolved. A needed review
   suppressed despite a changed result, rewritten derivation or open binding
   is a silent miss. Even a changed unselected branch changes the cited
   whole callee. Extra reviews of stable results are counted separately.
   Additional requested facts may independently require those reviews.
   Default unit facts describe structure and have no numerical obligation.
5. Count full, partial, zero and empty head batches. For every row compare
   the number of submissions plus reuses to the full head count. Require
   full recomputation for same-group inventory or environment changes,
   dirty explicit records and the unsupported reuse bundle `extended`.
   Require at least the selected caller to be queried for a changed, moved,
   unresolved, transitive or multiple edge under semantic profiles. This
   applies also to a scalar caller with an unchanged external dependency.
   For changes confined to another language group, the caller should remain
   reusable. A direct edge to an unchanged stationary target may be reusable.
   Report this observation without requiring a particular optimization.
   These are expectations for the current conservative contract. A future
   stronger proof might justify additional reuse. A difference in work alone
   does not establish a semantic error.
6. In separate timing rounds disable pending-range instrumentation. Alternate
   which side runs first for each edit, and compare every repeated report
   to its first answer. Sum elapsed review time by round, then report the
   median for each approach. Include parsing and ordinary report assembly.
   Exclude input generation, patch setup, scoring and serialization. These
   measurements are descriptive and depend on machine and edit mix.

### Reproduction

Use a new directory for each run. The scorer regenerates the frozen inputs
and labels to reject drift. Store the first-run files before timing. This
single-process harness temporarily patches review functions in the control
and must run outside a live application.

```sh
python -B -m evaluation.quality.review_dependencies freeze "$D"
sha256sum "$D"/inputs.json "$D"/labels.json evaluation/quality/review_dependencies.py
python -B -m evaluation.quality.review_dependencies observe "$D"
sha256sum "$D"/responses.json
python -B -m evaluation.quality.review_dependencies score "$D"
python -B -m evaluation.quality.review_dependencies freeze "$T"
python -B -m evaluation.quality.review_dependencies observe "$T" --rounds 4
python -B -m evaluation.quality.review_dependencies score "$T"
python -B -m unittest tests.test_review_dependencies
```

## First measurement

The first run used the 0.21.0 source snapshot, Python 3.13.18 and
Tree-sitter 0.25.2 on Linux. The Java, Python, JavaScript and TypeScript
grammar versions were 0.23.5, 0.25.0, 0.25.0 and 0.23.2. Before observation
the location check caught a constant name shared by an import and a return.
The generator now locates the expression inside its unique declaration.
The 93 distinct edit pairs, all location and decision labels and the scorer
were then frozen. Both observed runs used those same bytes.

All 603 incremental reports matched independent recomputation of the two
sides exactly. All 603 submission counts matched the required accounting.
There were no observed work-policy misses. The 1,962 base records and
1,980 head records include file units and explicit selections. The incremental
path submitted 1,501 head records and reused 479 (24.19%).

| Profile | Reviews | Full head | Partial | No new work | Empty head | Head submissions | Head reuses |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| structure | 84 | 33 | 51 | 0 | 0 | 195 | 165 |
| direct | 84 | 33 | 51 | 0 | 0 | 249 | 111 |
| combined | 84 | 33 | 51 | 0 | 0 | 249 | 111 |
| scalar | 84 | 49 | 35 | 0 | 0 | 286 | 74 |
| extended | 84 | 81 | 3 | 0 | 0 | 348 | 12 |
| paired | 84 | 78 | 0 | 3 | 3 | 78 | 3 |
| mapped | 81 | 78 | 0 | 3 | 0 | 78 | 3 |
| text-pair | 9 | 9 | 0 | 0 | 0 | 9 | 0 |
| text-map | 9 | 9 | 0 | 0 | 0 | 9 | 0 |

Of 600 nonempty head batches, 403 (67.17%) submitted every head record,
191 submitted a subset and six required no new head query. Full submission
does not exclude reuse of syntax trees or local graphs. All 387 required
full batches were full. All 132 required caller checks were observed,
including 16 runs that recomputed every head record. The caller was reused
in all 21 edits confined to another language group. The remaining 60
observational rows and three empty heads had no mandatory caller query.
In the direct and combined profiles, each of the six same-name or
stationary sibling controls kept the caller. Moving the target required
a fresh caller query even when the result ultimately stayed unchanged.

### What each profile established

The 519 semantic requests included 891 available side values and 114
deliberately unresolved sides, counting only present selections. All
complete primary answers agreed with the independently marked values
and exact positions. The 114 changed-value and 72 changed-proof requests
had byte-identical caller files. All 186 remained visible. The outcomes
were 360 exact decisions, 96 required deferrals, 30 conservative unresolved
decisions on changed dependencies and 33 extra reviews of stable results.
No wrong primary values, missing required edges, unsupported claims or
silent changes were observed on these semantic profiles.

The last two groups of 30 and 33 occurred entirely in `extended`. Its
`state` answers were correct. A whole-function selection supplies no
selected local read for `callers`, and `dependencies` reports limits for
indirect or non-call references, language groups and build configurations.
The union of requested facts kept each such item for review. In particular,
the 33 additional stable reviews measure the cost of a broader request.

The other 84 requests used the default unit bundle, which reports structure
and direct navigation. In all three layouts a two-hop change of value and a
two-hop equivalent rewrite both left that caller structurally unchanged.
Full recomputation gave the same six results. A review question about the
value or provenance of a transitive call therefore needs an explicit
semantic fact such as `state` or `interproc`. This panel makes no claim
about arbitrary language features, dependency graphs outside the supplied
files, or repository-scale performance.

### Timing and repeatability

Four alternating rounds on a single logical CPU yielded these elapsed
totals over all 603 reviews. Timed and first observations reproduced the
same response and score bytes. All four small unit tests passed.

| Computation | Round 1 (ms) | Round 2 | Round 3 | Round 4 | Median |
| --- | ---: | ---: | ---: | ---: | ---: |
| Incremental | 834.968 | 772.310 | 836.768 | 782.548 | 808.758 |
| Full | 868.627 | 852.490 | 849.562 | 832.690 | 851.026 |

The measured difference between medians was 4.97% of full time on this
mix. The control also rebuilds syntax and graph state, so the comparison
does not isolate the cost of checking a single direct edge.

| Artifact | SHA-256 |
| --- | --- |
| Inputs | `a083a4008bb6f8125b6c2aca7634c7a2042a15a8946d15c8112e537cc4ed96dd` |
| Labels | `a56c83d64dfc3f02e2656a461f19a02669530b3d672a9826b9c93a216800717f` |
| Registered script | `1f4673b05ec4c478a57f5156cabfdabe55fcdd286f7eebec29a5dc9b40d9a48c` |
| Observed engine | `a51880453156d741d4373f638510ba521f94eedca3baef08a105396be43f5b53` |
| Responses | `17b8113893c1e7f7e4abde09086453c0797ea766f21dcd757db99846b05818ac` |
| Score | `8df95997024cc514603b45998daccf5547c1bd14d7a04cc047ad67a1320bf744` |
| Timed observations | `c364a6203a63c15f6acbd1592aee3ea32071c5ca413c7f99babc890c2b6b804f` |

Responses and scores include an engine fingerprint. When testing a new
version, compare row contents in addition to the recorded fingerprints.
