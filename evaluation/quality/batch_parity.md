# Batch parity replay

This protocol checks full JSON decision equality only. It awards no points for
unresolved results and makes no claim about semantic accuracy or speed.

Freeze the same evaluator for both environments. The canonical UTF-8 JSON
SHA-256 of `corpus()` is
`d9866ba0abca3824eb0872e3f1798fb3b5cc1507ebfb6725ba73390b33805e61`.
Keys sort lexically with compact separators and Unicode preserved. Array order
matters. The code generates text in memory and never imports or executes it.
The ten files cover Java, JS, TS, TSX, ArkTS, Python, Go, C, C++ and Rust.
Each has six half-open UTF-8 byte ranges after a non-ASCII comment, including
two reads across a local reassignment, arithmetic or concatenation, and a
parameter reference. The four groups are forward (60), reverse (60),
cross-file repeats with adjacent duplicates (22), and empty selections (10).
Every group gets separate fresh views for singles and batch. Each view sees
all ten files. Each version therefore receives 152 single calls and four batches
covering the same 152 positions.

In each environment supply that version's public Inspector and Request classes
and a distinct output path. Run from the directory containing evaluation.

```python
from pathlib import Path
from evaluation.quality.batch_parity import collect
print(collect(Inspector, Request, Path("a.json")))  # use b.json for the second run
```

Recompute offline with the same frozen evaluator.

```python
import json
from pathlib import Path
from evaluation.quality.batch_parity import score
result = score(Path("a.json"), Path("b.json"))
print(json.dumps(result, ensure_ascii=False, indent=2))
raise SystemExit(0 if result["equal"] else 1)
```

For each group and zero-based position, all four hashes must agree. Each
report interns full dictionaries under `values[sha256]`. Ordered references
in `groups[group][mode]` retain duplicate rows. Errors remain inline and
always fail, including identical exceptions. A batch exception stops that
batch and missing positions fail. A returned invalid_input is a regular
decision. Input or digest corruption invalidates comparison. The score
includes failing positions, row references and their full dictionaries under
`differences`, plus reason counts in A/B order under `status`. Counts include
repeats and cover returned rows and captured errors only. Hashes allow
consistency checks and do not authenticate the producer.

Offline stub tests use only the Python standard library.

```sh
python3 -B -m unittest discover -s tests -p test_batch_parity.py
```
