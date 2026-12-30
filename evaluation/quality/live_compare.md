# Block liveness in a fixed source pipeline

Measure the cost of replacing one pure function while keeping the host engine,
front ends, symbol resolution, graph construction, output copying and query
ranges fixed at release 0.31.0. These are synthetic drawing exercises.
No application was sampled and none of the analyzed text is executable input
to this study. A Rust adapter is a separate implementation of the analysis.
The programming language of an adapter is independent of the source grammar.

## Frozen design

The benchmark uses six source grammars in a fixed order starting with Python, Rust, Java, Go,
TypeScript and C. Each grammar contributes one file per tier. Every measured
file contains repeated triples of independent functions. The first shape
updates a small set of slots, the second carries a value around loops and
diamonds, and the third keeps many simultaneously live colour names.
Block-scoped languages have distinct same-spelling siblings, including an
outer namesake in C, Go, Rust and TypeScript. Python uses one function-local
slot. Each method is selected by its exact UTF-8 byte interval after a Unicode
comment. Only the engine reads source syntax.

| Tier | Files | Functions | Source bytes | Straight updates | Loop diamonds | Colour slots |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Short | 6 | 54 | 18,711 | 7 | 1 | 5 |
| Medium | 6 | 36 | 52,140 | 58 | 7 | 24 |
| Long | 6 | 18 | 69,880 | 148 | 19 | 80 |

Six additional files contain 18 defensive controls. Each language has an
oversized local table, too many control blocks, and opaque control syntax.
Public queries also repeat one selection and request a partial non-node span.
The independently fixed 17 direct graphs include loops, a disconnected island,
same-spelling declarations, duplicate edges, nested and tied locations,
zero-width synthetic nodes, an event outside all blocks, and incomplete
inputs with duplicate diagnostics. Limits are exercised at both sides of
512 blocks, 128 declarations, 500,000 ownership checks and 65,536 iteration
work units. The last pair has no variables and 256 vertices. Every distinct
non-self edge gives 65,280 arcs. One self-edge changes acceptance. These are
direct contract probes above the public front end's normal size. Unowned
events and incomplete inputs are counted separately from budget boundaries.

Source SHA-256 is b52eb23cd72bd0d6a630d68140e404434475c0dde7bbcefd5c30572c0f303ca4.
The corresponding direct graph and truth commitment is
2ba40c3e617727ee96d40df0e7d2150a1daa660f94c441ed27d2996ce6e68432.
The raw reference commitment is
50ae5e8413bad689cf73b999e165ad0e420942c12eb4e05f42ccdcd60376687e.
Hashes of JSON values use UTF-8, sorted keys, compact separators and no final
newline. Serialized files append one LF and can have distinct file hashes.

## Semantic test

1. Use fresh public Inspector.at_many calls for symbols and control on full
   functions. Obtain flow from another fresh snapshot. Separately call the
   original liveness function on the detached public inputs. Preserve all
   three in the reference, sharing identical flow values.
2. Check every complete graph using independent forward search from each
   block for each variable. A use before any intervening write witnesses
   live-in. Reads in a read/write block count before the kill. Each search
   expands a vertex at most once. Live-out unions the successor entry results.
   Access ownership uses the narrowest positive-width containing span, then
   the lowest start and block ID. Empty sets, ordering, shadowed slots and
   diagnostic lists are significant. The check is relative to the supplied
   graph. It cannot establish the correctness of a parser, resolve path
   feasibility or prove the actual execution of any method.
3. Change both jstring.liveness.liveness and the bound reference in
   jstring.inspection inside a restoring context manager. Count actual public
   dispatches and hash the arguments before and after the timed series.
   Exactly 126 function inputs must match each time. No tap is timed.
4. Every round checks 108 timed public answers and 108 timed kernel answers,
   30 public controls, 18 direct control answers and 17 synthetic graphs.
   Each arm has 6,744 comparisons in 24 rounds. Match recursively with exact
   types, ignoring dictionary insertion order only. Direct arguments must
   remain unchanged. Exceptions, different positions, lost unknowns, reordered
   lists or budget differences invalidate equivalence. Reject speed claims
   for any failing arm. Retain per-round clocks, first pass, failure categories
   and changed-answer fingerprints independently of validity. Never combine
   the controls with timed cases.

## Timing and interpretation

First lock all inputs, oracle, driver and the original-only 24 rounds before
loading adapters. In the subsequent three-way study all six permutations
occur four times. Each arm takes each slot eight times. Rotate tiers and
alternate lane order and grammar direction within each permutation. The
original in the same round is the paired denominator. The earlier independent
run serves as a reproducibility check only.

Wall and process clocks cover each grammar file separately. Sum the files in
each requested stratum inside a round, then compute the ordinary median and
nearest-rank P95 (23rd sorted observation). Report original divided by trial
per round, median of those ratios, signed original minus trial durations and
number of faster rounds. Do not add per-language medians. No outlier removal.
One CPU, one process, deterministic hash seed, normal garbage collection, and
a collection outside timing before each tier and lane. Public measurement
creates a new Inspector and materializes at_many(facts='flow') results.
Kernel measurement calls the adapter on fresh detached symbols and graph
pairs and materializes all results. Argument restoration, source generation,
imports, loading the native library, graph truth search, validation, recording
and diagnostics are excluded from both clocks. The native call boundary is
inside the kernel time. Each adapter receives an untimed public dispatch check
before timing. This is a warm-process study with fresh source snapshots.

Results quantify this bounded workload only. Small generated files do not
measure large repositories, project indexing, file system traversal, cold
startup, incremental cache reuse, network traffic, peak memory or multicore
throughput. The three tiers intentionally vary the number of functions. The
selected shapes and frequency weights are explicit. A faster isolated kernel
can have a much smaller end-to-end effect.

