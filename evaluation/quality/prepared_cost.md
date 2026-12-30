# Same-base review cost

Run from the repository root with the same interpreter, dependencies, hash seed
and isolated CPU throughout. Make the driver available in both checkouts.
Keep the reference outside either checkout and record its printed canonical
SHA-256 separately with the two revision IDs and environment. Use fresh filenames.

```sh
export PYTHONPATH=. PYTHONHASHSEED=0
driver=evaluation/quality/prepared_cost.py
# Previous revision, no PreparedBase import
taskset -c 1 python -B "$driver" freeze ../reference.json
# Candidate revision, same reference and driver
taskset -c 1 python -B "$driver" run ../reference.json ../pairs.jsonl > ../summary.json
python -B "$driver" audit ../reference.json ../pairs.jsonl
```

The synchronous comparison uses the same before mapping throughout each series.
For example, in the local cell the two paths are equivalent to

```python
from jstring.review import PreparedBase, review
from evaluation.quality.prepared_cost import corpus

before, heads = corpus("local")
plain = [review(before, h, facts="parameters") for h in heads]
prepared = PreparedBase(before, java_index="syntax", incremental_syntax=False)
for h, expected in zip(heads, plain, strict=True):
    assert review(before, h, facts="parameters", prepared_base=prepared) == expected
```

Each synthetic file contains a brush comment and one Python, Java or JavaScript
width function. Each head independently rotates edits across balanced language
triples and changes a numeric literal. The base plus all four heads per cell fit
within 2 MiB. No source is compiled or executed. There is no repository traversal.

| Cell | Files | Edited per head | Disk cache | Incremental prepare / review |
|---|---:|---:|---|---|
| small | 12 | 3 | off | off / off |
| local | 72 | 3 | off | off / off |
| large | 300 | 3 | off | off / off |
| wide | 72 | 36 | off | off / off |
| warm | 72 | 3 | seeded | off / off |
| edit | 72 | 3 | off | on / on |
| fallback | 72 | 3 | off | off / on |

A uses the candidate revision's ordinary review API, constructing the base
inside each call. B constructs one PreparedBase per series. Both use syntax
indexing, parameter facts and stats. The fallback row tests a mode mismatch
separately. It cannot establish which internal path ran. Warm uses an independent
temporary directory per arm seeded by reviewing base against itself. Each warm
call must record hits. Incremental calls must report every edited file.

One excluded warm-up round precedes 64 paired rounds. Cell order rotates every
two rounds and arm order alternates within each pair of rounds. Budget roughly
one to three minutes on a quiet single core, subject to machine and cache speed.
Raw setup and call arrays contain wall and process CPU nanoseconds in that order.
Timing includes API construction and evaluation. Imports, corpus creation, cache
seeding, explicit garbage collection before each series, report checks, output
and teardown are excluded. Each series runs synchronously in one shared process.

Read through1, through2, through3 and total as cumulative wall time through
one to four heads, including setup once. Steady is the within-series median of
calls 2–4 alone. Summaries give arm medians and median paired A/B ratios. Values
above one favor B. Compare within each cell, keeping fallback separate. No
cross-cell claim or release threshold follows from these synthetic measurements.

Freeze compares each mode with ordinary uncached review. Run verifies this
reference again before timing. Every measured result including warm-up must match
the entire frozen canonical JSON digest (sorted keys, compact ASCII JSON, ordered
arrays). Expected changed units require review. Missing units, unexpected status,
incomplete or conditional facts, mapping limits, source errors, counter failures
and digest differences invalidate the run. Discard partial files after failure.
Audit checks the recorded schedule, durations, counters and per-head hashes
against the supplied trusted reference. Raw reports are discarded, so offline
audit cannot authenticate a fabricated trace or repeat report validation.
