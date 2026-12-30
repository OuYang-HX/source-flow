# A shared Java syntax tree for a drawing exercise

This independent Rust crate measures what is saved by consuming a capture before its syntax tree is dropped. It makes no changes to ast-grep or source-flow. The Java text is data throughout. The benchmark never runs the Java samples or the Python data-flow solver.

## What was actually compared

The precompiled rule and loaded UTF-8 strings are shared between native passes in one process. Each pass creates fresh trees. The closest comparison is between **single** and **double-hit**. Both create identical owned match and structural records. Double-hit gives up access to the original tree and groups by file before a new parse of each file containing at least one hit. This includes coordinate recovery and grouping overhead. Double-all reparses even files without hits. Match performs the same scan and materializes only the normalized keys.

The last two columns start a fresh ast-grep 0.51.4 process for each sample, traverse the fixture directory, read source files and consume real NDJSON into Rust records. CLI plus replay adds a grouped in-memory parse of the matching files and the same structural pass. Its two measured intervals are added within each observation. CLI timing cannot isolate the cost of serialization, process startup or disk access. Native timings exclude input loading and rule compilation. Hashing, answer sorting, evidence I/O and validation are outside the timers.

Elapsed milliseconds per complete group, median / nearest-rank p95, 24 measured rounds per row.

| Java files | Bytes | Hits | Match | Single | Double-hit | Double-all | CLI stream | CLI plus replay |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2 | 1,047 | 4 | 0.278 / 0.310 | 0.393 / 0.423 | 0.497 / 0.582 | 0.582 / 0.593 | 4.478 / 4.551 | 4.793 / 4.887 |
| 20 | 10,470 | 40 | 2.679 / 2.859 | 3.612 / 3.803 | 4.836 / 5.199 | 5.345 / 5.500 | 8.339 / 8.675 | 10.591 / 10.983 |
| 100 | 52,350 | 200 | 13.190 / 15.944 | 17.742 / 17.958 | 23.861 / 24.804 | 26.493 / 26.886 | 24.922 / 27.060 | 35.651 / 38.935 |
| 500 | 261,750 | 1,000 | 65.290 / 65.773 | 88.081 / 89.778 | 118.776 / 121.120 | 132.165 / 136.520 | 108.017 / 116.985 | 161.787 / 170.334 |

For 500 files, the relative reduction between medians is 25.84% against double-hit. The median paired saving is 30.58 ms. Forward and reverse medians for single were 88.22 and 88.03 ms. All 96 size-round pairs favored single here. The structural work itself costs time, with a median paired increase of 22.89 ms over match at 500 files. This is a shared host, one pinned logical CPU at nice 15. These are warm, replicated small-file measurements with constant hit density. They do not predict large methods, other rules, other grammars, full data-flow latency or a production service level. The two warmup runs are recorded separately. No sample was discarded.

## Interface and checks

1. Load the unchanged teaching rule in protocols/width.yml with [ast-grep-config](https://crates.io/crates/ast-grep-config/0.51.4) and use CombinedScan. The [suppression comment](https://ast-grep.github.io/guide/project/lint-rule.html) guard matters. Using the bare matcher directly returned one extra diagnostic on the eight controls.
2. In [src/lib.rs](src/lib.rs), scan reads `m.get_env().get_match("WIDTH").unwrap().get_inner_node()` through [ast-grep-core](https://crates.io/crates/ast-grep-core/0.51.4). The returned tree-sitter node is borrowed from this document. Walk the enclosing method while the document is still live. Retain owned UTF-8 half-open spans instead of exposing tree pointers across language or process boundaries. This crate forbids unsafe code in its own Rust modules.
3. Keys cover file, rule ID, language, exact match and capture text, both byte ranges and both endpoint line and Unicode scalar column pairs. Relative file separators are normalized. The full original CLI records remain available. Other CLI fields such as styling and messages are outside the comparison. Only this rule, Java, one capture and the registered syntax subset were tested. The demo makes no claim about a complete replacement for CLI configuration, ignores, language injection, rewriting or output formatting.
4. Hand-indexed checks cover the whole method, method name, parameter and direct local declaration names, the ordinary same-spelling identifiers after those declarations, assignment vs read syntax, and capture membership. The probe does not resolve types, prove symbol identity or evaluate reachability, heap updates, aliases or cross-file values. Each hit walks its method again. These tiny methods do not test scalability with many hits in a single large method.
5. In the 500-file group there were 2,000 declaration and 3,500 reference positions across 1,000 method captures. All groups including the eight separate control files had exactly one normalized answer digest and one full structural digest across strategies and traversal orders. The 7 control hits comprised 3 precise structures and 4 explicit abstentions covering lambda, nested local, initializer and malformed syntax. CRLF, multi-byte identifiers, an astral character before a capture, two hits in one method, and a field with the spelling of a parameter were checked. Two files correctly produced no matches. CLI directory traversal itself retains its own order. Source order is alternated in the native stages and grouped replay. Full per-record data, the original schedule and both direction strata are preserved.

## Reproduction

Run from this unpacked directory. The first command is a read-only standard-library check requiring Python 3.11 or later. It re-derives registered truth, checks all hashes, reconstructs every CLI projection and recalculates the timing summary without launching Rust or Java.

```sh
python3 -B verify.py
```

A fresh run on Linux needs a clean Cargo environment with crates.io, Rust 1.95, a C toolchain for the parser dependencies, and the registered Linux x86-64 ast-grep binary in AST_GREP. Use a new output directory. Set CPU numbers to available logical CPUs. No scanner binary, package cache or build output is bundled.

```sh
export CARGO_HOME="$PWD/run-cargo" CARGO_TARGET_DIR="$PWD/run-target"
export CARGO_BUILD_JOBS=2
python3 -B register.py run-data
taskset -c 2,3 nice -n 15 cargo fetch --locked
taskset -c 2,3 nice -n 15 cargo test --release --frozen --test registered -- --test-threads=1
taskset -c 2,3 nice -n 15 cargo build --release --frozen
taskset -c 2 nice -n 15 "$CARGO_TARGET_DIR/release/drawing-ast-bridge" run-data run-result "$AST_GREP"
python3 -B score.py run-result > run-summary.json
```

A different scanner hash is rejected to keep this measurement pinned. Python creates input data and scores evidence outside the measured process. The two public example templates and original YAML come from source-flow 0.31.0 examples/dataflow. The release generator's file digests are in protocols/release.json. Each batch was checked against evaluation.quality.pipeline_cost.fixture, including its independent package substitution. The syntax controls use the same rule.

## Evidence and dependency boundary

- [Protocol](protocols/plan.md), frozen inputs and labels in register.py, and schedule in protocols/schedule.json. The registration and candidate manifests are protocols/FROZEN and protocols/CANDIDATE. The full first run is in evidence/first. Each row of times.jsonl addresses the corresponding answers and original CLI stream by SHA-256. Repeated byte-identical payloads occupy a single file. The 530 observations include 480 timed and 50 warmup and control observations. [Summary](evidence/summary.json) reports timings in nanoseconds.
- The official [Java grammar 0.23.5](https://docs.rs/tree-sitter-java/0.23.5/tree_sitter_java/) uses ABI 14. The linked tree-sitter 0.27.3 runtime reports supported versions 13–15. Core and the adapter share the same runtime in this binary. Neither this check nor output equivalence establishes a stable pointer ABI to an independently linked Python binding, a scanner executable or another grammar.
- The release build used fresh official crates.io downloads and a clean target directory, locked and then built offline. The 80 registry checksums were verified. Both 0.51.4 packages record upstream revision 1407b7cde661629a8fe3cf79667b11aedda1214f in package metadata. The separately identified 0.51.4 repository tag points to b4e26d3. The experiment pins package contents, without relying on tag identity. See Cargo.lock, protocols/registry.json, protocols/versions.txt and protocols/notes.txt.

