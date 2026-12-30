# Updating one drawing fragment

This optional in-memory Rust experiment reuses the Java adapter, local checker, manifest and unchanged lock from drawing-slice. The executable therefore retains that package name. The unchanged width.yml matches drawWidth($WIDTH). No Java is compiled or executed.

In ast-grep-core 0.51.4, public Root::edit delegates to StrDoc::do_edit. Its perform_edit calls Tree::edit and its parse receives the edited old tree. This permits parser reuse without a fork. The experiment never retains node references across edits. Each arm rematches the whole file and recomputes each slice. No cross-method resolution, symbol index or incremental rule cache is involved.

The Python renderer records spans while emitting UTF-8 and explicitly links parameter, copy and self-update inputs. The Rust input decoder skips those labels. Each graph entry is [definition, is_parameter, ordered pairs of read and source definition]. Intervals are half-open byte offsets. The self-update reads the previous x. A method beyond 64 statements returns Exhausted with no partial graph. The checker assumes straight-line int snippets, does no Java type checking and also caps files at 4096 bytes.

## Review

Run in this directory with standard Python 3. The local freeze is a reproducibility record without an external timestamp. The raw stream includes both warm-up answers and per-arm nanoseconds, SHA-256 and tree/result check flags. The offline verifier checks those records against the templates. Rebuild to independently rerun the tree comparisons.

```sh
python3 -B verify.py
```

For a new run use Rust 1.95, a C toolchain, cached locked crates and an available CPU. Preserve the original stream.

```sh
export CARGO_TARGET_DIR="$(mktemp -d)"
nice -n 15 taskset -c 2 cargo build --release --locked --offline -j1
nice -n 15 taskset -c 2 "$CARGO_TARGET_DIR/release/drawing-slice" > "$CARGO_TARGET_DIR/new.jsonl"
python3 -B verify.py "$CARGO_TARGET_DIR/new.jsonl"
```

See protocol.md for timing boundaries. Each observation starts with either a ready old snapshot and splice or ready new text. The results exclude snapshot creation, edit discovery, disk and editor integration. These are repeated timings of fixed synthetic examples.

## Recorded run

All 16 cases passed across 384 measured pairs plus warm-ups. Per post-edit population, 245 solved hits and one exhausted hit agreed with labels, including three files with empty hit lists. The nine local, insertion and method-deletion cases met the frozen criterion, each winning 24/24 with median full/edit ratios 1.255–1.641. The six broad edits (line conversion plus comments, or clearing all calls) gave 0.714–0.872. Their single splice covers much of the file. The over-limit edit was near parity. This supports trying parser reuse for narrow edits. It does not establish a general switching threshold or a production gain.
