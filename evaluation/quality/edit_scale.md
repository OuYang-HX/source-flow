# Cold two-snapshot review of a drawing lesson

Protocol registered before sampling. Use 40 generated Java classes with pure
palette methods up to 6 or 18 KiB per file. Change the first 1, 10 or 40 files.
Replace one middle color literal per affected file or all palette literals,
preserving byte lengths. Hold one separate caption literal query per file fixed
on both sides. Include actual values. Compare the default and incremental_syntax=True
using fresh review calls. Require identical complete reports, expected changes,
40 unchanged answers, no source errors and equal common evaluation counters.
Record incrementalFiles separately. No source is run or compiled.

Use one process, hash seed zero. Run one excluded pilot pair per cell.
Target 24 measured pairs per cell, reducing uniformly to the largest even
count fitting 160 process CPU seconds at pilot rates (minimum two). Stop after
a complete even round block if measured CPU reaches 190 seconds. Rotate cell
order by one each round and alternate which arm runs first within each cell.
Retain pilots and failures. No outlier filtering. Measure elapsed and process CPU
nanoseconds around review only, including construction of both evaluators and
fact lookup. Exclude fixture generation, rule discovery, I/O and validation.
Cold refers to snapshot state. Python and parser libraries stay loaded.

Report medians in milliseconds and median paired elapsed time ratio
(default / opt-in, above one favors opt-in), plus strict opt-in wins.
These descriptive results concern uniform edits and stable query positions,
without dependency changes, on one host. They do not estimate startup, CI
latency, or the distribution of changes in real repositories.

Run from the project root with the project dependencies installed. Choose an
unused file for each run. Offline summary needs only Python's standard library.

    PYTHONHASHSEED=0 python -m evaluation.quality.edit_scale run pairs.jsonl
    python evaluation/quality/edit_scale.py summarize pairs.jsonl

## Reading the archive

The sample used CPython 3.13.5, tree-sitter 0.25.2 and tree-sitter-java
0.23.5. One untimed-for-analysis default smoke call on the first cell checked
the result schema before pilots. The pair order starts with default for even
cell indices in even rounds (zero-based, width varying fastest). Pilots use
round -1 and natural cell order. CPU budgets refer to the timed calls.
A single measurement compares two snapshots with 40 explicit paired records.
The clock covers review through return, excluding report comparison and
destruction of the returned object. The default omits the option entirely.

In [pairs.jsonl](results/edit_scale/pairs.jsonl), each digest covers the sorted-key
JSON of the complete return value. The live check also compares the objects
directly. Default incrementalFiles is zero when the counter is absent.
The last line records completed rounds, measured CPU and pilot CPU in ns.
The [summary](results/edit_scale/summary.json) lists distinct opt-in
incrementalFiles counts per cell. These count edited trees accepted by the
parser and exclude identical files. A zero means the measured call did not
accept an edited tree. The ratio uses paired observations, so dividing the
two time medians may give a different value.

## Observed paired elapsed ratios

All 288 measured pairs and 12 pilots passed the agreement checks. Each entry
shows the median default / opt-in ratio and the number of opt-in wins out of 24.

| KiB per file | Edited / 40 | One color | All colors |
|---:|---:|---:|---:|
| 6 | 1 | 1.0114 (15) | 0.9976 (10) |
| 6 | 10 | 1.0516 (21) | 0.9954 (10) |
| 6 | 40 | 1.1756 (24) | 0.9963 (10) |
| 18 | 1 | 1.0106 (17) | 1.0052 (14) |
| 18 | 10 | 1.0731 (23) | 0.9975 (11) |
| 18 | 40 | 1.2345 (24) | 0.9961 (10) |

All local changes used edited trees. For one changed file, the median ratio
was close to one at both sizes. The largest observed benefit came from small
changes across all 40 larger files (385 versus 313 ms median elapsed).
Wide changes used zero edited trees and all six median ratios stayed within
0.6% of one. These observations alone cannot establish equivalence.
