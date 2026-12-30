# Can a drawing rule feed a local data slice directly?

This standalone experiment uses the ast-grep Java matcher and its own Tree-sitter nodes. The rule is the unchanged examples/dataflow/width.yml. No Java code is executed. See protocol.md for the frozen hypothesis, population and timing boundaries. Registration is a local hash record, not an externally timestamped commitment.

## How the evidence works

- register.py renders annotated Java fragments into cases.json. Definitions and uses are hand-linked by number. Its closure gives independent expected results. freeze.json binds the inputs, labels, protocol and dependency pins. The Rust Case decoder reads only the source.
- src/main.rs adapts the Java language implementation from drawing-ast-bridge. The single arm passes get_inner_node() from WIDTH to the method checker. The second arm records spans and maps them onto an independently parsed tree for each matched file. Both use the same checker. No persisted pointer or tree crosses the file boundary.
- A forward method pass validates every statement. It resolves operands before installing the new definition, so copies and self-updates keep their old inputs. Each draw records the binding at that exact call. The backwards traversal starts from the selected binding, follows only recorded inputs and deduplicates definitions. Edges retain repeated operand occurrences. The checker repeats per hit. This measures the cost of tree reuse without a method cache.
- The tagged Outcome distinguishes Solved, Unsupported and Exhausted. Result errors (Fault is a string) stop collection on scanner, remap or byte consistency failures. A panic would also invalidate the run. No fallback fills in missing facts. Caps apply after ast-grep matching. This checker assumes ordinary teaching snippets, has no Java compiler or type resolver and does not establish general Java validity. Grammar errors anywhere in the file can reject a method.
- run/python.json retains the raw public Inspector responses, including outside-subset captures. run/versions.json identifies the engine modules and Rust source by SHA-256. verify.py joins each interface by its own IDs and compares UTF-8 byte spans, including binding role and input edges. It checks root agreement across both Python views. Unsupported and exhausted cases have no shared Python status contract. No comparison of throughput with Python is intended.
- run/rust.jsonl contains warmup and measured pairs in order and the canonical encoded answer once. The driver compares all 800 batch byte strings internally and writes one digest per arm outside the timer. Statistics check all recorded hashes and pair order, then compare the decoded output against the registered answers. Each measured time covers 416 in-memory files. Treat these as repeated timings of one fixed synthetic workload, not independent samples of real projects.

## Replay

Work from this directory. Offline review of the included evidence needs only Python 3 with its standard library. Run without optimization so assertions remain enabled.

```sh
python3 -B register.py
python3 -B verify.py
python3 -B -m unittest test_verify
```

To collect fresh timings, supply the original jstring package and its Python environment, Rust 1.95 with cached locked dependencies, and a C toolchain. Choose an available CPU and keep build artifacts outside the evidence directory. The output directory must be new.

```sh
export CARGO_TARGET_DIR="$(mktemp -d)"
PYTHONPATH="$ENGINE" nice -n 14 taskset -c 2 "$PYTHON" -B bench.py rerun
python3 -B verify.py rerun
```

No source engine snapshot, downloaded registry, binary or CLI is bundled. The timer excludes rule compilation, case loading, digest checks and filesystem access. No claims about branch handling, alias analysis, source discovery, incremental editing, production speed or CLI interoperability follow from this exercise.

## Recorded first run

All 26 inputs agreed with registration. The 28 captures gave 9 solved slices, 17 unsupported cases and 2 exhausted cases. One file had no hit. All 9 comparable Python results matched the same oracle. The other 19 captures remain separate.

Single-tree median was 21.876 ms per arm versus 35.166 ms for remapping on a second tree. Paired reparse/single ratios ranged from 1.561 to 1.677, median 1.610. Single was faster in all 24 pairs. This includes reparse and remapping together. Two deliberately oversized examples are part of that workload.
