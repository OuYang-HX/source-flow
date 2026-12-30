# Retaining both versions

Run from this directory with the parent experiment present. Standard Python 3 rechecks the freeze, regenerated inputs, both template answers, digests, success flags, pair ordering, counts and score. The parent renderer supplies base labels via sketch(n, "base"). The summary repeats the same standalone component medians for each case's two rows. A ratio above one favors editing. The registration is local and has no external timestamp.

```sh
python3 -B verify.py | diff -u summary.txt -
```

To repeat the live tree comparisons with cached dependencies, Rust 1.95 and a C compiler, select an available CPU if needed.

```sh
work=$(mktemp -d)
export CARGO_TARGET_DIR="$work/target"
python3 -B prepare.py "$work/src"
nice -n 15 taskset -c 6 cargo build --manifest-path "$work/src/Cargo.toml" --release --locked --offline -j1
nice -n 15 taskset -c 6 "$CARGO_TARGET_DIR/release/drawing-slice" > "$work/new.jsonl"
python3 -B verify.py "$work/new.jsonl"
```

## Review of the parent experiment

The original comparison matches its stated boundary. Its seed clone precedes the clock, which can also warm memory for the edit arm. The old tree was parsed once, never solved. The renderer already found the splice. Treat those figures as repeated update costs for a ready mutable snapshot with a supplied change. They do not measure retaining the old version from two source strings. The parent uses the first edited result as its reference and checks fresh parses against it. This still checks equality in both directions. Its Python labels independently constrain the answers.

In ast-grep-core 0.51.4 the StrDoc edit path edits the tree then calls parse(Some(&self.tree)). This allows reuse but does not quantify reused nodes. Both paths still scan every match and rebuild local read edges. Neither checks Java compilation, types or interprocedural behavior. Structural equality here covers ordered children including punctuation, kind IDs and ranges with points. It does not separately compare field names, identities or parser state. Offline Python checks the recorded flags. Live Rust is required to reproduce the structural comparisons.

See protocol.md for timing. Both modes keep the original snapshot alive. Only editing needs an extra mutable copy. The cached full arm can leave the old tree untouched. Destruction of both returned snapshots is out of scope. Independent component probes include timer overhead, which can be material for small clones. Cases are fixed, modes run in fixed order, and no comparison across different runs isolates a single causal effect.

## Recorded result

All 768 measured comparison pairs passed correctness checks, plus warm-ups and 384 component pairs. With both versions solved from source, 8/16 qualified. With prior results cached, 9/16 qualified. The two-method deletion won 23/24 from source but fell short at 1.0535, versus 1.2314 cached. In all six broad edits fresh parsing had a lower median time in both modes. The statement-limit case stayed near parity. Standalone medians ranged from 80 to 280 ns for cloning and 110 to 2630 ns for discovery. The smaller gains when solving both versions include substantial shared work on the old file.
