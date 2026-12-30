# Polyglot TITLE latency

## Reproducing this measurement

Run from the frozen 0.30.0 repository root in its Python environment with
the project's ast-grep 0.51.4 binary and authorized prebuilt grammars.
`AST_GREP` selects the executable. `CWE_GRAMMARS` names a directory
containing arkts.tgz and sql.tgz. The original hashes are validated before
a temporary custom-language configuration is used. No configuration from
a source project is executed, and no network access is needed. The
benchmark reads the original 11 example files, their rule pack and their
saved output. It never runs or compiles a source example.

```sh
python -B -m unittest discover -s tests -p test_polyglot_cost.py
python -B -m evaluation.quality.polyglot_cost freeze new-registration
python -B -m evaluation.quality.polyglot_cost run new-observations
python -B -m evaluation.quality.polyglot_cost verify new-observations
```

Use fresh output directories. Run and verify are separate. Verification
recomputes all grades and distributions from the raw records. It requires
the original examples and protocol. It does not start the CLI or scanner.
Retain the registered source version when comparing systems. The first
measurement uses Python 3.13.5 on Linux x86-64 pinned to one logical CPU
at low priority. Every child inherits that affinity. The two processes in
the actual OS pipeline may overlap while waiting for each other. There
were no bytecode caches under the project's jstring directory. Python
-B disables writing new bytecode caches. Preinstalled interpreter and
dependency caches can still be used.

## Interpreting the intervals

Each single-file scan loads the same complete set of 11 rules and both
custom grammars as the combined scan. The measurement evaluates this
specific public demonstration, including its fixed startup overhead.
It is unsuitable for ranking parsers against each other. File sizes,
numbers of expressions, constructs, data flow and the proportion of
unknowns differ. The combined scan is one directory traversal. The
single-file sum represents eleven separate launches on those same files.

The CLI process uses the project's documented `python -m jstring` entry
point. It delegates to the same `jstring.cli.main` as the source-flow
console script. There is no dependency solver or shell launcher in the
interval. The scan and annotation arms are different measurements from
the live pipeline. The scan arm captures the original NDJSON bytes.
The annotation arm reads the corresponding saved records, resolves the
specified sources and emits the entire annotated stream. The live pipe
connects a fresh scan directly to a fresh annotation process. Timing
starts before spawning and ends after output collection and both exits.
Grammar verification, temporary configuration and score validation are
outside the clock. Startup controls measure fresh processes running
`python -B -c pass`, `python -B -c 'from jstring.cli import main'` and
`ast-grep --version`. Process startup and import timings include shutdown.

The resident operator creates a new source snapshot for each group from
bytes already in memory and separately measures the corresponding
`Evaluator.at_many` batch and an immediate repeat. The repeat can reuse
internal work. The final in-memory annotation pass includes NDJSON
decoding, source alignment, batched evaluation and UTF-8 encoding. It
excludes file reads, process creation, option parsing and external I/O.
Times are per group. No division by file length or record count is used.
There is no extrapolation to larger repositories or production traffic.

## Registration and evidence

The registered panel SHA-256 is
`9083ef4a3fd7151b2001b95a12030c008006a03768ae899cf86f1f6f378d4547`.
The saved observation directory contains the task, process environment,
the actual order and elapsed nanoseconds for each trial, an exact output
dictionary indexed by SHA-256 and a recomputable summary. Verification
requires that every output body is linked by at least one trial.
The archived records in each ordered lane are reversed together with
source arguments in half of the sessions. For live streams identity is
checked by file, rule, language and both byte ranges. Source text, capture
text and all original metadata are compared in addition to checking
kind, values and the presence of a reason for each unknown.

There are 24 formal rounds plus one retained rehearsal. Adjacent rounds
reverse the ordering of groups, arms and startup controls. Across rounds
each group occupies all 12 ranks twice. Each arm is first six times per
group. The rehearsal is checked but omitted from distributions. No formal
sample is trimmed. The median is the arithmetic mean of the central
pair and p95 is nearest rank, or the second largest of 24 times.

## Measured on the frozen 0.30.0 sources

Every cell lists the median and nearest-rank p95 across 24 sessions.
The combined row covers the same originals as the 11 single-file rows.
The cold times below are milliseconds per fresh process or fresh pipeline.

| Group | UTF-8 bytes | Captures | Constant / finite / unknown | Scan | Annotate | Pipeline |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| c | 112 | 1 | 1 / 0 / 0 | 14.362 / 17.726 | 113.303 / 148.259 | 127.741 / 155.744 |
| cpp | 146 | 1 | 1 / 0 / 0 | 14.535 / 18.254 | 115.266 / 137.687 | 129.268 / 153.806 |
| ets | 203 | 2 | 1 / 0 / 1 | 14.579 / 17.767 | 113.936 / 139.760 | 129.548 / 155.939 |
| go | 171 | 1 | 0 / 1 / 0 | 14.528 / 17.385 | 112.311 / 141.688 | 128.524 / 155.123 |
| java | 142 | 1 | 1 / 0 / 0 | 14.308 / 17.638 | 104.092 / 129.706 | 118.336 / 144.503 |
| js | 79 | 1 | 1 / 0 / 0 | 14.558 / 17.903 | 113.939 / 141.500 | 127.813 / 156.373 |
| mixed | 1392 | 14 | 10 / 2 / 2 | 16.598 / 20.159 | 144.016 / 178.145 | 160.003 / 187.030 |
| py | 67 | 1 | 1 / 0 / 0 | 14.490 / 17.430 | 110.852 / 132.790 | 125.854 / 152.722 |
| rs | 98 | 1 | 1 / 0 / 0 | 14.452 / 17.413 | 112.458 / 137.458 | 125.842 / 151.461 |
| sql | 163 | 3 | 1 / 1 / 1 | 14.374 / 17.511 | 106.142 / 136.169 | 120.268 / 157.357 |
| ts | 114 | 1 | 1 / 0 / 0 | 14.346 / 17.630 | 112.295 / 138.290 | 127.011 / 153.997 |
| tsx | 97 | 1 | 1 / 0 / 0 | 14.450 / 17.631 | 112.928 / 144.302 | 127.666 / 151.717 |

The resident times below are microseconds per group. Service includes
NDJSON ingestion and serialization in memory on the same snapshot.

| Group | Snapshot | First evaluation | Immediate repeat | Resident service |
| --- | ---: | ---: | ---: | ---: |
| c | 130.312 / 150.093 | 210.758 / 251.434 | 91.636 / 118.712 | 199.473 / 251.334 |
| cpp | 153.852 / 182.432 | 222.383 / 279.114 | 102.442 / 129.852 | 223.029 / 273.724 |
| ets | 180.762 / 216.464 | 381.991 / 476.047 | 221.309 / 303.745 | 409.346 / 506.478 |
| go | 126.287 / 146.782 | 251.549 / 301.214 | 134.902 / 174.393 | 245.119 / 310.124 |
| java | 149.067 / 177.023 | 113.992 / 137.532 | 70.836 / 100.161 | 184.593 / 235.604 |
| js | 108.462 / 125.022 | 265.404 / 316.825 | 139.488 / 192.703 | 259.344 / 344.015 |
| mixed | 1025.331 / 1246.369 | 1846.738 / 2391.216 | 1283.874 / 1712.066 | 2165.423 / 3285.770 |
| py | 110.892 / 127.572 | 188.577 / 225.703 | 82.326 / 104.981 | 195.418 / 245.484 |
| rs | 115.467 / 126.332 | 169.418 / 192.283 | 66.056 / 83.951 | 172.227 / 212.554 |
| sql | 125.742 / 156.392 | 122.822 / 153.242 | 68.611 / 92.882 | 298.314 / 379.536 |
| ts | 120.421 / 143.023 | 305.280 / 370.546 | 169.363 / 220.263 | 275.414 / 352.535 |
| tsx | 124.087 / 173.243 | 303.985 / 412.817 | 156.462 / 228.224 | 275.284 / 397.866 |

Startup and launch strategy controls in milliseconds

| Control | Median / p95 |
| --- | ---: |
| cliImport | 93.585 / 114.752 |
| python | 17.158 / 21.302 |
| sgVersion | 3.515 / 4.238 |
| mixed | 160.003 / 187.030 |
| singles | 1394.862 / 1659.067 |

Order check in milliseconds per fresh pipeline. Each split has 12 rounds.
Nearest-rank p95 in these half samples equals the respective maximum.

| Group | Forward | Reverse |
| --- | ---: | ---: |
| c | 127.081 / 156.452 | 128.923 / 155.744 |
| cpp | 127.252 / 148.679 | 134.991 / 156.161 |
| ets | 128.743 / 155.939 | 134.197 / 157.024 |
| go | 127.505 / 155.123 | 135.024 / 203.095 |
| java | 118.336 / 140.881 | 117.855 / 154.265 |
| js | 127.830 / 158.710 | 127.069 / 156.373 |
| mixed | 164.183 / 181.119 | 159.285 / 191.964 |
| py | 126.971 / 154.872 | 125.184 / 152.722 |
| rs | 125.869 / 151.461 | 125.840 / 154.296 |
| sql | 120.268 / 147.839 | 120.329 / 158.120 |
| ts | 127.596 / 156.934 | 127.011 / 153.997 |
| tsx | 129.214 / 198.896 | 127.348 / 150.070 |

## Findings and limits

The combined live pipeline took **160.003 ms** at the median and
**187.030 ms** at p95. The timed sum of eleven single-file pipelines
per round had median 1394.862 ms and p95 1659.067 ms. The ratio of the
two medians is 8.72 for these small tasks. This supports batching
in this demonstration. The CLI import control alone took 93.585 ms at
the median. Reusing the already loaded process and existing snapshot
gave a median 1.284 ms for the direct query batch and 2.165 ms with
in-memory NDJSON annotation. Those comparisons change the work included.
They cannot isolate a cache effect or establish a constant speed ratio.

Forward and reverse combined pipeline medians were 164.183 and 159.285 ms.
The 24 observations include operating-system scheduling and concurrent
machine activity. No cache flush, worker pool, throughput test or serving
endpoint was used. The resident benchmark measures one Python process
with already-loaded language packages. A console installation with
bytecode caches can have different startup costs.

All 14 original capture locations matched the reference, with 10 single
values and 2 finite sets. The Go branch retains two captions. The SQL
conditional retains the two alternatives. The ArkTS mutable subtitle
and the SQL display-name column remain explicitly unknown. This gives
12 resolved captures and 2 expected abstentions. It does not establish
general accuracy. None of the 24 formal rounds or the rehearsal showed
missing or extra rows, changed metadata, wrong values, order errors in
the ordered arms, stderr emissions or nonzero process exits.
The combined pipeline thus provided 336 repeated record checks on
14 distinct captures. Repetition supplies timing observations only.

The SHA-256 of the recomputed timing and grade summary is
`4e05cef53d4128461b159fb336bf6644df16255a683e88080e169333d78f35c1`.
