# Drawing transfer cost, protocol drawing-39-v1

Use the same interpreter settings, working directory convention and idle host
conditions across runs. Report host, interpreter and engine revision separately.
From the project root with the intended engine on the import path run

    from jstring import Inspector, Request
    from evaluation.quality.transfer_cost import collect
    collect(Inspector, Request, "drawing.jsonl")

Use a fresh output path. A partial file is evidence of interruption and fails
validation. Offline analysis needs only the standard library and this module.

    from evaluation.quality.transfer_cost import summarize
    print(summarize("drawing.jsonl"))

Run stub checks with python3 -BS -m unittest discover -s tests -p test_transfer_cost.py.

## Fixed inputs and state

Each case triple is [number of call edges, calls per layer, unrelated functions].
Use the Cartesian product [1,3,6,7] × [1,2,3] × [0,48] in that order. These
ASCII drawing texts exist only as strings supplied to Inspector for analysis.
Never run, compile or import them. Every layer calls the next function with
the same parameter at distinct sites. Thus a complete structural answer has
copies ** depth routes ending at draw's color. Extra margin functions introduce
no calls. The comparison includes all lazy work and cannot isolate index cost.

Each case has two recorded warmups followed by 16 measured trials. Each trial
prepares requests outside timing, then records five perf_counter_ns boundaries
around four consecutive operations in a single process with default GC.

1. build constructs a fresh Inspector over one file.
2. first asks about dot's ink relative to draw's color on that fresh view.
3. repeat reuses the same request object on that view.
4. move keeps ink fixed and selects draw's pen in a distinct request.

Cold means first query on this view. Process and OS caches can be warm.
Repeat and move describe request history without assuming a cache hit.
Results stay live through the fourth operation. Evidence extraction, hashes,
I/O and view teardown are outside timing. No timing subtraction or outlier removal.

## Audit

The 432 canonical JSON lines retain warmups, exact schedule, monotonic ticks,
SHA-256 of generated text, half-open byte spans in sketch.py, and each decision's
status, comparison, completeness, reasons and routes. Routes store relation,
origin span and call spans in leaf-to-entry order. Hash each line's object
without sha256 using compact sorted ASCII-escaped JSON without a newline.
This detects accidental corruption and provides no authentication.

Offline verification regenerates positions and all route combinations for solved
answers, checks entry/all-copies versus other/no-copy, checks incomplete answers
for unknown comparison, reasons and empty routes, and checks chronology,
schedule and hashes. Unexpected failures propagate. Examine counts for every
phase including warmups. Causes count reason occurrences including warmups.
Costs are measured median and maximum wall nanoseconds with sample counts,
separated by phase and outcome. Exhausted means the engine reported a budget
limit. Unsupported is a separate incomplete outcome. Neither measures successful
throughput. Report mixed outcomes explicitly and never credit exhaustion as a
speedup. This fixed grid only locates observed boundaries within its samples.
