# Drawing slice follow-up

On a Windows host with the GBK locale the first supplemental subprocess ignored the UTF-8 environment setting under `-E` and failed to decode the registered cases before checking them. The launcher now passes `-X utf8` explicitly. The original sources, registered cases, outcomes and scoring are unchanged.

The original population remains 26 files and 28 captures. The nine solved observations still agree. This check pins the original SHA256SUMS, verifies its entries and recomputes the original result with a fresh Python interpreter that ignores optimization environment settings. Explicit checks also require each selected root use to be definitely assigned and uniquely bound to the expected definition in both complete Python views. A missing or contradictory view fails the replay for any of those nine observations.

Four in-memory negative controls change copies of the original observations. They exercise a previous assignment selected in place of the latest one, a disagreement within reaching facts, a potentially unassigned root and an incomplete response. Each must fail for its own reason.

The ten new Java texts are parser inputs only. They check capture position, outcome and the complete solved graph at each limit and one unit beyond. For example, 62 updates of the form `n=n+b;` depend on both parameters and visit 64 definitions. A 63rd update reaches 65 definitions while the draw still fits in 64 statements. These observations stay separate from the original statistics. The new log retains the analyzer's paired output for consistency checks only. This adds no speed estimate or Python coverage claim.

Run from the original drawing-slice directory with the supplemental files alongside it.

```sh
python3 -B supplement.py
PYTHONOPTIMIZE=2 python3 -B -OO supplement.py
```

To regenerate the separate Rust observations in a disposable directory with the locked dependencies cached, run the following from that same directory. The checker uses only the source field of each generated case.

```sh
set -eu
work="$(mktemp -d)"
cp Cargo.toml Cargo.lock width.yml "$work/"
cp -R src "$work/"
python3 -B supplement.py --cases > "$work/cases.json"
cmp "$work/cases.json" boundary-cases.json
(cd "$work" && CARGO_TARGET_DIR="$work/target" cargo build --release --offline --locked -j1)
"$work/target/release/drawing-slice" > "$work/replay.jsonl"
tail -n 1 "$work/replay.jsonl" > "$work/rows"
tail -n 1 boundary-run.jsonl | cmp - "$work/rows"
```
