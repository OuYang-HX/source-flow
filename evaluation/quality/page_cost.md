# Context page output cost

Use trusted local source trees and the candidate Python environment. From the project root on Linux or Windows, substitute the two root directories containing jstring. Run once per host with a fresh output filename. Use the same snapshots for audit.

```
python -B evaluation/quality/page_cost.py run --baseline OLD --candidate NEW --output host1.json
python -B evaluation/quality/page_cost.py audit --baseline OLD --candidate NEW host1.json host2.json host3.json
```

Each line of stdout summarizes one host in input order. The raw file contains every measured observation, source SHA-256 values with normalized line endings, OS and Python version. Audit recomputes expected output from synthetic inputs, checks hashes, sizes, arm order, output and metric fields, and recomputes medians without timing. It cannot authenticate a host or prove timings. Snapshot markers check the expected source spelling and may need updating after refactors.

Both real CLI modules run in one interpreter. Only review_cli.py comes from OLD for the join arm. All other imports including context_pages come from NEW on both sides. The comparison isolates CLI output changes even when the source trees differ elsewhere. Git reads and review generation are stubbed. Each size gets a fresh synthetic palette report with multibyte filenames. Binary stdout counts bytes and LF pages and hashes the stream without keeping the result. Its work is included in both measurements. The page budget is 65536 bytes and the spool threshold is 256 KiB. Larger outputs exercise temporary storage. Use a writable local temp directory.

For each of 32, 512, 2048 and 8192 items, each arm warms up once, followed by eight pairs alternating the first arm. A separate invocation per arm measures peak Python allocations with tracemalloc. Each run covers _run through return, excluding imports prepared in advance, argument parsing, fixture creation, patch setup and forced garbage collection. Process CPU and elapsed times use nanoseconds. CPU time may round to zero on coarse clocks, especially on Windows. Inspect individual samples and compare within hosts. Peak excludes the prebuilt report, OS caches and untracked native allocations. These measurements do not estimate total application memory, repository analysis time or terminal throughput. No speed or memory threshold is applied.

## Three modes with optional temporary storage

For a candidate with `--spool-pages` use the following from the candidate root.

```
python -B -m evaluation.quality.page_modes run --baseline OLD --candidate . --output host1.json
python -B -m evaluation.quality.page_modes audit --baseline OLD --candidate . host1.json
```

This retains the same inputs, measurement boundaries, warmup and one allocation run per arm. Each size has twelve ordered triples, all six permutations twice, in the existing `pairs` field. The new default retains validated pages in memory and writes each separately. The optional spool can put context, paths and metadata in the system temporary directory. Both validate the entire result before the first write. Output device failure during delivery can still leave partial output. The two-arm script selects the spool explicitly when available. Use each trial's original snapshot and driver to reproduce its hashes.
