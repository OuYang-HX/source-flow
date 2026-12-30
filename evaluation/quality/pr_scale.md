# PR review cost at fixed hit count

This panel measures the in-memory public record review and all pending
context pages. The original baseline and revised source maps are already
in memory. A fresh source scan provides real paired hits, outside the
timing interval. Git access, disk reading, scanning, process startup,
and full local report serialization are excluded. The files deliberately
contain very little code, from 1919 to 19391 bytes per snapshot. None
of the timings estimates a larger application or an end-to-end Git job.

## Reproduction and verification

Use a project checkout with the engine and Python packages of 0.31.0,
the original review API and ast-grep 0.51.4. The initial machine was
Linux x86-64, Python 3.13.5 and a single low-priority logical CPU.
The optional AST_GREP environment variable selects the binary.
Fresh registration and replay each need a new output directory.

```sh
python -B -m unittest discover -s tests -p test_pr_scale.py
python -B -m evaluation.quality.pr_scale freeze fresh-registration
python -B -m evaluation.quality.pr_scale run fresh-observations
python -B -m evaluation.quality.pr_scale verify fresh-observations
```

The verification operation uses the Python standard library alone.
It reads the saved scanner records and validates their bytes and
positions against the regenerated drawing texts. It rechecks source
and protocol identities, signed directions, value pairs, evidence,
original locations, exact retained sets and the full timing schedule.
It recomputes the summary from original reports, page and timing records.
No analyzer, scanner, source execution, VCS or network is needed for
this step. Check the archived byte hashes separately. The stored engine
digest identifies the measured engine. Offline checking cannot attest
to execution of a particular binary on its own.

## First results and interpretation

All 21 cells were measured for one rehearsal plus 42 formal trials,
giving 882 included paired observations. Each cell has 36 actual call
sites. The paired and mapped reports agreed on every item after ordering
by original location, and every repeat within the same order agreed.
All nine auxiliary profiles returned the corresponding complete report.
No failed direction, source alignment, evidence, context retention or
header check was observed. Report SHA-256 is
`cc74ce34b2dab5d5c6d62e7ee2fb083166fe3cb4617fd124c0f0f910d80187a4`.

For each changed helper, four dependent calls were identified even
though their caller bytes did not change. Twenty-six determinate items
remained unchanged, including the two reads of the other constant in
the edited file. In the unrelated edits and unchanged snapshots all
30 determinate items stayed unchanged. All six open expressions were
explicitly unresolved and kept in each cell. During helper edits the
condensed list contained ten items. Otherwise it contained six.
These are checks on named classroom constructs, with repeated related
scenarios. An absence of errors here yields no general accuracy estimate.

Combined helper-edit medians ranged from 10.518 to 10.843 ms at 10 files,
14.865 to 15.640 ms at 100 files and 34.229 to 38.002 ms at 500 files.
The upper tail of the unrelated TypeScript edit at 500 files reached
59.262 ms at p95 and 63.893 ms maximum. The forward and reverse p95
values for that cell were 40.261 and 63.026 ms. There was no timing
filter, and the data do not identify why particular observations were
slower. The page-encoding median was at most 0.301 ms in any cell.

Each edit leaves 24 unchanged-language captures eligible for logical
reuse and refreshes the 12 in the edited language, even on an unrelated
edit. The unchanged control reports 36 reused. The public counters
express logical work, including duplicate requests coalesced on a
shared snapshot. All persistent cache counters were zero. A separate
post-measurement check of the same Evaluator update inputs confirmed
identity of 9, 99 or 499 unchanged syntax roots after a one-file edit,
respectively. That direct identity check observes tree reuse only.

At 500 files the three auxiliary helper-edit profiles assigned 46.31
to 49.67 percent of profiled review time to the two snapshot initializers
and 33.91 to 38.93 percent to paired evaluation. Language detection
was called 1000 times per comparison, taking 13.55 to 14.56 percent
cumulatively. There were 572 path validations and 8.78 to 9.67 percent
in those checks. The TypeScript helper profile recorded 15.95 percent
in the two ECMAScript link index constructors, and the Python helper
profile recorded 12.04 percent in the two Python link constructors.
These are single, instrumented profiles. Nested cumulative times overlap.

Potential improvements for a separate experiment include reusing verified
path metadata inside one request, resolving the suffix once when possible,
and lazily creating the Java index for the revised snapshot when no Java
site must be refreshed. Preserve extension overrides and the two version
states for inferred headers. File-local immutable syntax summaries could
support link rebuilding, with fresh validation of each current module
environment. No optimization was applied or timed here.


## Per-cell results

Each timing reports median / nearest-rank p95 in milliseconds over 42 trials.
Combined spans the call and encoding of all pending context pages.
The last three counts are before, after and reused from the public statistics.

| Files and edit | Review | Pages | Combined | Evaluated / reused |
| --- | ---: | ---: | ---: | ---: |
| 10/called-java | 10.249 / 11.845 | 0.261 / 0.285 | 10.518 / 12.128 | 36 / 12 / 24 |
| 10/called-py | 10.543 / 12.085 | 0.260 / 0.304 | 10.809 / 12.360 | 36 / 12 / 24 |
| 10/called-ts | 10.587 / 12.183 | 0.257 / 0.286 | 10.843 / 12.448 | 36 / 12 / 24 |
| 10/other-java | 10.129 / 11.131 | 0.174 / 0.190 | 10.312 / 11.310 | 36 / 12 / 24 |
| 10/other-py | 10.430 / 11.790 | 0.173 / 0.187 | 10.601 / 11.972 | 36 / 12 / 24 |
| 10/other-ts | 10.507 / 11.437 | 0.173 / 0.201 | 10.688 / 11.623 | 36 / 12 / 24 |
| 10/same | 8.589 / 8.786 | 0.172 / 0.187 | 8.770 / 8.954 | 36 / 0 / 36 |
| 100/called-java | 14.599 / 16.366 | 0.264 / 0.286 | 14.865 / 16.631 | 36 / 12 / 24 |
| 100/called-py | 15.134 / 17.123 | 0.262 / 0.279 | 15.402 / 17.402 | 36 / 12 / 24 |
| 100/called-ts | 15.368 / 16.453 | 0.262 / 0.287 | 15.640 / 16.738 | 36 / 12 / 24 |
| 100/other-java | 14.702 / 16.033 | 0.175 / 0.194 | 14.881 / 16.227 | 36 / 12 / 24 |
| 100/other-py | 15.110 / 15.848 | 0.175 / 0.199 | 15.288 / 16.038 | 36 / 12 / 24 |
| 100/other-ts | 15.520 / 16.927 | 0.175 / 0.191 | 15.694 / 17.118 | 36 / 12 / 24 |
| 100/same | 11.952 / 12.936 | 0.174 / 0.194 | 12.125 / 13.119 | 36 / 0 / 36 |
| 500/called-java | 33.914 / 36.265 | 0.301 / 0.354 | 34.229 / 36.564 | 36 / 12 / 24 |
| 500/called-py | 35.551 / 38.467 | 0.300 / 0.324 | 35.856 / 38.770 | 36 / 12 / 24 |
| 500/called-ts | 37.694 / 42.836 | 0.295 / 0.315 | 38.002 / 43.135 | 36 / 12 / 24 |
| 500/other-java | 34.308 / 37.185 | 0.200 / 0.226 | 34.513 / 37.382 | 36 / 12 / 24 |
| 500/other-py | 35.707 / 40.821 | 0.200 / 0.235 | 35.912 / 41.035 | 36 / 12 / 24 |
| 500/other-ts | 38.168 / 59.070 | 0.198 / 0.230 | 38.367 / 59.262 | 36 / 12 / 24 |
| 500/same | 27.088 / 29.456 | 0.197 / 0.228 | 27.289 / 29.674 | 36 / 0 / 36 |

The following counts refer to one 36-site panel per cell. Trials
compare repeated observations of those same sites. Strict checks require
direction, values, proof, helper site when applicable and original locations.

| Files and edit | Strict / 30 | Identified / affected | Dropped | False impact | Extra stable reviews | Open controls / 6 | Kept |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10/called-java | 30 | 4 / 4 | 0 | 0 | 0 | 6 | 10 |
| 10/called-py | 30 | 4 / 4 | 0 | 0 | 0 | 6 | 10 |
| 10/called-ts | 30 | 4 / 4 | 0 | 0 | 0 | 6 | 10 |
| 10/other-java | 30 | 0 / 0 | 0 | 0 | 0 | 6 | 6 |
| 10/other-py | 30 | 0 / 0 | 0 | 0 | 0 | 6 | 6 |
| 10/other-ts | 30 | 0 / 0 | 0 | 0 | 0 | 6 | 6 |
| 10/same | 30 | 0 / 0 | 0 | 0 | 0 | 6 | 6 |
| 100/called-java | 30 | 4 / 4 | 0 | 0 | 0 | 6 | 10 |
| 100/called-py | 30 | 4 / 4 | 0 | 0 | 0 | 6 | 10 |
| 100/called-ts | 30 | 4 / 4 | 0 | 0 | 0 | 6 | 10 |
| 100/other-java | 30 | 0 / 0 | 0 | 0 | 0 | 6 | 6 |
| 100/other-py | 30 | 0 / 0 | 0 | 0 | 0 | 6 | 6 |
| 100/other-ts | 30 | 0 / 0 | 0 | 0 | 0 | 6 | 6 |
| 100/same | 30 | 0 / 0 | 0 | 0 | 0 | 6 | 6 |
| 500/called-java | 30 | 4 / 4 | 0 | 0 | 0 | 6 | 10 |
| 500/called-py | 30 | 4 / 4 | 0 | 0 | 0 | 6 | 10 |
| 500/called-ts | 30 | 4 / 4 | 0 | 0 | 0 | 6 | 10 |
| 500/other-java | 30 | 0 / 0 | 0 | 0 | 0 | 6 | 6 |
| 500/other-py | 30 | 0 / 0 | 0 | 0 | 0 | 6 | 6 |
| 500/other-ts | 30 | 0 / 0 | 0 | 0 | 0 | 6 | 6 |
| 500/same | 30 | 0 / 0 | 0 | 0 | 0 | 6 | 6 |

## Fixed captures across growing source snapshots

## Registration

This is a source-only benchmark for the public in-memory
`jstring.review.review` and `jstring.review_context.context_pages` APIs
of the 0.31.0 engine with SHA-256
`50f69f18cfe3e2824eaeaf7acba64dadad02a481bd8805e2987661ccd8a661a8`.
It uses original classroom strings, ordinary declarations, local aliases
and direct cross-file calls in Java, TypeScript and Python. All inputs
are inert source bytes. The project and the adapter do not compile,
execute or import any classroom input. The scanner is ast-grep 0.51.4
running one thread with only the three registered syntactic patterns.

The manifest hash is
`0caa29ab7f1adabb3bb0fb566163dc36f39aad4c9148201f13598e0d5e9f2d00`.
Each baseline has three caller files, three helper files and same-language
unrelated color declarations filled to 10, 100 or 500 files. Both sides
of each comparison have identical byte counts and file names. There is
one unchanged control per size. The other six conditions each edit one
literal in one language, either in an unreferenced declaration or in
the called function. The caller files never change. No declaration
names are ambiguous. Cross-file results assume the named imports and
ordinary explicit declarations supplied in the snapshot.

| Files | Java | TypeScript | Python | UTF-8 bytes per side | TITLE captures |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 10 | 4 | 3 | 3 | 1919 | 36 |
| 100 | 34 | 33 | 33 | 5129 | 36 |
| 500 | 167 | 167 | 166 | 19391 | 36 |

The number of files is the intended variable. Bytes and declarations
grow too, so the measurements cannot separate their individual effects.
The 500-file observation is an explicit in-memory API exercise. It
exceeds the documented default CLI file limit of 256. Neither Git
operations nor persistent caches are used.

## Labels and acceptance

The oracle records the exact enclosing call and expression byte offsets,
line, language, literal value and expected relation before any scan.
Each language has four direct or aliased uses of the called function,
four local constants or copies, two uses of an unchanged constant in the
helper file and two open argument expressions. The four dependent
values change only when the corresponding helper's prefix changes.
Every use of the other constant stays known and unaffected. An open
parameter has no finite candidate assumption. These six controls per
mixed panel must stay unknown in both versions and be kept for review.

Thus every no-change or unrelated edit has 30 stable values and 6
open controls. Each helper edit has 4 changed values, 26 stable values
and 6 open controls. A value-changing call site must be impacted with
both expected values and a retained review item. A dropped impact,
an impact retained only as unknown, an incorrect impact on a stable
site, an extra retained stable item, an unresolved value and an evidence
gap are separate quantities. The strict count requires both correct
values, location, status, nontruncated proof and, for a cross-file
reference, both corresponding helper literal positions. All positioned
proof steps must align with the supplied snapshot. A compact context
must retain precisely the pending items and page offsets. Full reports,
including all unexpected results, are kept. No analysis is modified by
any grade. No general precision, recall or downstream finding is inferred.

## Measurement

The scanner runs once on each of the 21 complete snapshots. The same
baseline scan for a size feeds each paired review at that size. Both
scans must contain exactly the registered original positions irrespective
of order. The scanner output and one elapsed time per snapshot are
recorded outside the review benchmark. The 36 fixed hits are reused
across file counts and edits. The resulting 756 scenario positions and
their repetitions are correlated.

The primary arm calls the public review function with before and after
source byte maps, before and after scanner records, TITLE capture,
include_values=True and an empty stats dictionary, selecting the default
string review. It then consumes all context pages. The report call and
all page encoding are timed separately using perf_counter_ns. Combined
time covers both. The CLI, scanner, import, input preparation, archival
JSON encoding and grading are outside these intervals.

A retained rehearsal traverses all 21 cells once before 42 formal
rounds. There are 21 rotations, each followed by its exact reverse.
Each cell occurs twice at each rank. In reverse traversals the source
maps and both hit orders are reversed as well. The old and new record
lists always have opposite order to rule out ordinal pairing. Every
call builds its own snapshots. Median and nearest-rank p95 retain all
42 formal times per cell. P95 is the 40th order statistic. Warmup
observations are preserved separately. Every complete response and
page set is archived by hash. Repeat stability compares exact bytes
within each order and canonicalized items and statistics across orders.

An auxiliary mapped review uses only the newer hits in each direction.
The same unchanged call sites should yield identical items and stats
after sorting by their original locations. This control is outside
the latency distribution. The stats for a record review count logical
evaluations and shared selections. They do not measure physical parser
reuse or a persistent cache hit. The expected accounting is 36 before
and 36 after plus reused in total on the new side. Only one language
group is edited at a time.

One final profile for each size and edited helper language uses cProfile
on review alone. It verifies the full report against the corresponding
unprofiled call. It stores only analyzer module names, function names,
line numbers, call counts and durations. Cumulative durations overlap.
Profiling is diagnostic and excluded from latency estimates. Every
reported time concerns these small artificial programs and a single
review process. It is unsuitable as a production service guarantee.
