# Receiver query cost

Run from a trusted checkout with its Python environment (Python 3.10+,
Java parser installed, both facts enabled). The driver may live outside
the checkout. Point DRIVER at the directory containing evaluation and tests.
Use a new output directory per engine. The engine label identifies the
checkout for reporting only. Record the actual revision independently.

```sh
export PYTHONPATH=. PYTHONHASHSEED=0
python -B "$DRIVER/tests/test_receiver_cost.py"
python -B "$DRIVER/evaluation/quality/receiver_cost.py" \
    --engine "$REVISION" --rounds 6 --out "$OUTPUT"
```

Pin the process to one available CPU and use the same Python, parser,
hardware and load for comparisons. Use even round counts to balance order.
One discarded full pass precedes measured rounds. Each case and size runs
both facts back to back, reversing their order each round.

Each ASCII Drawing.java has 100 methods. Query the return variable in the
first method (a one-site PR proxy), then in all 100 distinct methods on
the same source. This measures no diff, review orchestration or file I/O.
No Java is compiled or run. Width methods return constants without effects.

| Brush source | inferred complete per N | receiver complete per N |
| --- | --- | --- |
| new Dot | N with 2 | N with 2 |
| if/else assigns Dot or Line | 0 | N with 2 or 4 |
| open Brush parameter | 0 | 0 |

Zero requires an explicit unresolved type-only result. Joined timings include
additional answers and cannot establish speedup at equal coverage. These
synthetic results do not predict project-wide performance.

Cold includes a new Inspector, parsing and one at_many call in a warmed
process. Reuse repeats that call immediately on the same Inspector.
Collection before construction, validation and hashing are outside the timers.
Times cover entire batches. An exception, missing or reordered row, unexpected
answer, unequal repeat or inconsistent round aborts the run. Only accept a
run with summary.json and 12 times rounds rows in raw.jsonl. Raw rows retain
nanoseconds, zero-based round, complete count and source and answer hashes.
To recompute medians in milliseconds and verify order, run from the same root.

```sh
PYTHONPATH=".:$DRIVER/evaluation/quality" python -B - "$OUTPUT" <<'PY'
import json, pathlib, sys
from receiver_cost import summarize
root = pathlib.Path(sys.argv[1])
report = json.loads((root / 'summary.json').read_text())
rows = [json.loads(line) for line in (root / 'raw.jsonl').read_text().splitlines()]
if summarize(rows, report['rounds']) != report['results']:
    raise ValueError('summary mismatch')
PY
```
