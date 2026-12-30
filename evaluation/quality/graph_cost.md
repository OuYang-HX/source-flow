# Paired drawing cost, drawing-pair-40-v1

Place graph_cost.py beside the unchanged transfer_cost.py. Use Python 3.10+
from the project root. Supply the public API and a fresh output path.

    from evaluation.quality.graph_cost import collect
    collect(Inspector, Request, "paired.jsonl")

Replay needs only the two protocol modules and the standard library.

    from evaluation.quality.graph_cost import summarize
    report = summarize("paired.jsonl")

Run synthetic checks with
`python3 -BS -m unittest discover -s tests -p test_graph_cost.py`.
Record host, interpreter settings, engine revision and load separately.
Use the same working directory for replay if positions contain absolute paths.

## Schedule

Use drawing-39's 24 ordered cases of depth, calls per level and extra functions.
The ASCII texts are analysis inputs only. Never execute, compile or import them.
Each case starts AB, then BA, alternating for two warmup pairs and 16 measured
pairs. A asks input_transfer and B asks transfer_graph. Each arm constructs
a fresh view over one file, queries ink against color, repeats that request
object and queries ink against pen. Five perf_counter_ns readings bound these
four consecutive operations. All answers stay live through move. Requests,
evidence extraction, verification, hashing and file operations are outside
timing. Lazy work, GC, process caches and order effects can affect these times.

## Audit and interpretation

The 864 LF-terminated rows include warmups. Encode JSON as compact sorted UTF-8
with ensure_ascii=False. SHA-256 covers each row excluding sha256 and LF.
The source hash covers the exact drawing bytes. Each evidence hash and byte
length covers the entire returned JSON fact, including labels and metadata.
Within each case, arm and phase, store each distinct fact at first occurrence,
then reference its digest. Decision reason is recorded separately each time.
A uses null node and edge counts. Its solved path and relation totals are
derived from routes. Unresolved totals are null in summaries of individual
decisions and must be absent from the graph fact. Errors propagate. Preserve
partial logs and rerun with a new path. Checksums do not authenticate logs.

Replay regenerates the schedule and checks clocks, references and metadata.
For each solved fact it consumes the Cartesian multiset of leaf-to-entry call
spans exactly once, checking color origin, relation, comparison and completeness.
Every graph edge in this grid has one step. Traversal is bounded by expected
depth and rejects disconnected nodes. Label spelling is immaterial. Incomplete
answers require reasons, unknown comparison and no partial route or graph.

Counts and causes separate warm and measured observations. Each costs key is
phase/A-status/B-status. Build uses built/built independently of query outcomes.
Only solved/solved measures mutually solved queries. All other query strata
describe incomplete work on one or both sides. Within each stratum report
sample size, each side's median nanoseconds and the median of individual
paired B/A durations. Do not interpret an early stop as a speedup. No trimming
or extrapolation beyond this teaching grid.
