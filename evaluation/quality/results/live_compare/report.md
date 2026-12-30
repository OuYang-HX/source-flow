# Paired block liveness results

The paired run compared the original 0.31.0 implementation, an optimized
Python implementation and a Rust adapter called from Python via ctypes.
It used a single CPU in a low-priority CPython 3.13.18 process with
Tree-sitter 0.25.2. All 20,232 repeated checks matched the reference.
The totals count repeated checks, not independent programs. See the
[protocol](../../live_compare.md) for the workload and measurement boundary.

## Timings

Wall times are milliseconds per batch, given as median / P95 across 24
rounds. Ratios use the median of paired original time divided by candidate
time. That ratio generally differs from the ratio of two displayed medians.

| Lane and tier | Original | Python | Rust adapter | Python ratio | Rust ratio |
| --- | ---: | ---: | ---: | ---: | ---: |
| Public, all | 217.332 / 231.741 | 176.922 / 193.186 | 137.699 / 157.025 | 1.169 | 1.549 |
| Public, short | 21.826 / 24.727 | 20.732 / 23.474 | 18.879 / 21.501 | 1.050 | 1.152 |
| Public, medium | 65.239 / 68.680 | 55.804 / 68.100 | 49.271 / 61.293 | 1.150 | 1.297 |
| Public, long | 127.811 / 135.055 | 98.382 / 112.253 | 68.542 / 84.965 | 1.286 | 1.850 |
| Kernel, all | 93.943 / 98.203 | 50.102 / 53.552 | 12.737 / 14.306 | 1.833 | 7.035 |
| Kernel, short | 4.605 / 5.464 | 3.519 / 5.098 | 1.643 / 1.888 | 1.284 | 2.819 |
| Kernel, medium | 20.299 / 22.487 | 11.680 / 14.109 | 4.302 / 5.938 | 1.673 | 4.649 |
| Kernel, long | 68.505 / 70.777 | 34.805 / 37.497 | 6.631 / 8.464 | 1.930 | 10.177 |

The two candidates each beat the paired original on all 24 aggregate
rounds for both lanes. In a secondary direct comparison the Rust adapter
beat optimized Python on 24 of 24 aggregate public rounds with a median
ratio of 1.276, and on 24 of 24 aggregate kernel rounds with a median
ratio of 3.857. The corresponding public ratios were 1.096 on short,
1.129 on medium and 1.424 on long batches. The native kernel still
leaves parsing, control flow, binding, result construction and copying
on the public path. Neither lane measures project-wide analysis.

The next table splits the same measurements by the source language of
the exercise. These groups overlap the time table above. Each includes
all three sizes. Times are public medians / P95 in milliseconds.

| Parsed language | Original | Python | Rust adapter | Python ratio | Rust ratio |
| --- | ---: | ---: | ---: | ---: | ---: |
| Python | 34.431 / 39.132 | 29.350 / 32.118 | 23.572 / 26.060 | 1.185 | 1.498 |
| Rust | 35.283 / 39.554 | 28.947 / 33.381 | 22.569 / 25.459 | 1.179 | 1.525 |
| Java | 34.665 / 38.961 | 27.769 / 32.319 | 21.583 / 25.888 | 1.219 | 1.576 |
| Go | 35.449 / 43.394 | 29.543 / 33.505 | 23.020 / 28.083 | 1.198 | 1.523 |
| TypeScript | 34.489 / 38.890 | 28.347 / 30.912 | 22.564 / 28.332 | 1.210 | 1.528 |
| C | 37.285 / 40.543 | 30.148 / 32.776 | 24.324 / 27.183 | 1.224 | 1.545 |

All measured strata had lower wall medians with both candidates. P95
had exceptions. Optimized Python exceeded original time on short Java
and TypeScript kernels and the short Go public batch. The Rust adapter
also exceeded the original on short Go public time. Relative to optimized
Python, Rust had higher P95 for medium Java and TypeScript public batches
and medium Python kernel time. For example short Go public P95 was
3.995 / 5.441 / 4.716 ms in implementation order. Optimized Python beat the
original on 19 of 24 short public rounds. The Rust adapter beat the original
on 23 of 24 such rounds.
A 24-round P95 uses the second highest reading. Treat isolated tail
movements as observations rather than stable predictions.

## Validation and limits

Each arm had 5,184 timed semantic checks, 1,152 public-source and direct
guard checks, 120 ordinary abstract graph checks, 24 unowned events, 72
incomplete inputs and 192 accepted or rejected budget boundaries. Each
part matched exactly. The public entry dispatched 126 times in both the
preflight and postflight with the registered symbol and graph inputs.
Unknown answers, reason order and limits remained intact. The sample
contains ordered statement graphs, no general malformed native inputs.
It makes no claim about error handling outside this finite panel.

The timed corpus contained 108 functions with 11–171 blocks and 3–86
variables each. There were 5,418 blocks and 11,808 read/write events.
The workload is too small and specialized for conclusions about repository
scans, typical workloads or the performance of unrelated analyses. Host
noise, compiler choices and a different shape mix can change the results.
No estimator of syntax-independent native benefit is implied.

The separate original-only run finished before the candidate modules were
loaded. Its 6,744 checks matched. Public time was 222.427 / 235.238 ms and
kernel time was 93.245 / 98.122 ms. These observations are preserved outside
the paired speed calculations.

## Offline review

The raw compressed reference preserves public flow, detached function symbols,
control graphs and counts. Each timed ledger records order, arm, grammar,
tier, per-file clocks, strict comparison flags and counts. An exact match
uses the corresponding shared reference answer. Raw response equality is
checked during execution. Offline replay recomputes graph truth and timing
statistics from retained inputs and observations. It cannot independently
observe the return value of a historical invocation. Rechecking actual
candidate equality requires rerunning the given adapters.

From the root of this bundle, the verification steps need only standard
Python. The optional unit tests additionally require a project installation
for the dispatch test. All analysis records exclude local paths and binaries.
```sh
D=evaluation/quality/results/live_compare
python -B -m evaluation.quality.live_compare verify "$D/fixed" "$D/reference"
python -B -m evaluation.quality.live_compare verify "$D/fixed" "$D/paired"
python -B -m evaluation.quality.live_recount "$D/reference" | cmp - "$D/original-recount.json"
python -B -m evaluation.quality.live_recount "$D/paired" | cmp - "$D/paired-recount.json"
python -B -m unittest discover -s tests -p test_live_compare.py
```

The post-measurement recount checks every stored stratum using another
calculation, and adds descriptive candidate-to-candidate ratios and the
tail exception inventory. It leaves the frozen comparison unchanged.

## New measurement

Use fresh output directories and the registered 0.31.0 Python source
package. Only intentionally selected trusted research implementations
should be loaded. Supply both candidate modules and the prebuilt native
library. Each module must expose liveness(symbols, graph) synchronously
without mutating inputs. The adapter must resolve its own native dependency.
Neither implementations nor binaries are distributed with this evidence.
The registered build provenance supplied by the experiment coordinator
specifies rustc 1.95.0, cdylib, edition 2021, optimization level 3, unwind
panics, stripped debuginfo and warnings denied. Only artifact hashes are
used to identify the files that were measured. No compiler was invoked by
the benchmark.

The following command pattern assumes a Linux host, available single CPU
number in CPU, and explicit paths in the four adapter variables.
```sh
export PYTHONHASHSEED=0
study() {
  nice -n 16 taskset -c "$CPU" python -B -m evaluation.quality.live_compare "$@"
}
study register my-fixed
study reference my-fixed my-reference
study paired my-fixed my-paired --original my-reference \
  --python "$PY_IMPL" --rust "$RS_ADAPTER" --native "$NATIVE_LIB" \
  --rust-source "$RS_SOURCE"
study verify my-fixed my-paired
```

The original registration fingerprint is
bd73df65e6a2fb2b0ded07303c118cfc3fab3539160387962a001261653ba311.
The reference-only file manifest fingerprint is
f395f70e8ad8a8e7b3c5838b372c72e7b17449cefef5be3f974c7dba1e891821.
The paired file manifest fingerprint is
577433450a1c853ea0ccddf369fd434359ead91b27587167e243768c28809daf.
The paired time ledger object hash is
c0bb5e6c3320d8f04b04df4a25fc963bc33dcb95e30515c0210ce33a39178cef.
