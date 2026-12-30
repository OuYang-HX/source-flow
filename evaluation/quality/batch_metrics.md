# Paired hot batch protocol

Run from this public directory with Python 3.11+ and the engine dependencies
installed in the same environment. Each root contains jstring/ directly or
under typedbridge/. Supply 0.37 first. Record both revisions and interpreter.

```sh
python3 -B -m unittest discover -s tests -p test_batch_metrics.py
PYTHONHASHSEED=0 python3 -B evaluation/quality/batch_metrics.py "$BASE_ROOT" "$CANDIDATE_ROOT" > paired.json
```

Two persistent workers import their own engine. Generated Java is only data
for inspection. Never compile, import or execute it. The ordered input digest
is 877eb9eba7fa016395cc6e7cd9427334251dd6f0ad90d8613d7431c974342fe7
over compact sorted-key ASCII JSON of sources and batch mapping.
Number, literal, concat and open each use 12 expressions. Mixed alternates
value and syntax, repeat cycles four queries six times, files alternates two
units. Each has 24 rows. Local has 12 assigned-variable expressions.
Each round includes all 132 requests, duplicates included.

Each version first answers every request singly on a separate inspector per
case. Check file, byte span, fact completeness and reason. Compare ordered
full to_dict rows as canonical JSON across versions and against every batch
including warmup. A and B are reference SHA-256 hashes. Inspect statuses
for abstentions. Agreement measures compatibility, not independent correctness.
Any discrepancy or worker error invalidates the run. Retain stderr, stage,
nonzero exit and any partial JSON. Never remove a failed case.

For each case warm once AB then measure AB BA four times, synchronously.
Only decide_many is timed with perf_counter_ns on the same hot inspector
per case and version. Exclude startup, fixtures, requests, IPC, conversion
and verification. Keep all raw nanoseconds. Primary ratio is the median
of eight paired A/B total-time ratios, summing all cases by round before
division. Above one favors B. Also report all per-case ratios and counts.
No trimming or adaptive stopping. Wall time depends on host and engines.
