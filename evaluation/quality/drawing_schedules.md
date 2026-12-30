# Two-lane drawing schedule replay

This independent, frozen evaluation exercises the public `interleavings`
contract on hand-written and generated drawing text. There are two separate
entry points, each a finite sequence of annotated ordinary actions. Each
shared token is either available or held by one entry. A return requires
ownership. Finishing retains every token not explicitly returned. A temporary
wait requires an enabled peer. A terminal schedule has no enabled next step.

These are abstract choices under normal completion of ordinary steps. No call
spelling determines an effect. Neither scheduling policy nor runtime behavior
is inferred. No classroom example is compiled, imported or executed.

## Construction and checks

Hand calculations cover 14 small plans, each rendered in ten languages.
The explicit reference enumerates enabled prefixes using ownership and a
visit log. It never merges histories until counting distinct progress-and-order
states and edges. It cross-checks the manually recorded outcomes, order,
terminal progress pairs and possible waiting lanes. A second short-word
enumerator independently rejects impossible prefixes using sets of tokens
retained by each lane. Opposite joint orders can share the same final progress.

Five long-boundary plans per language use closed formulas and a forced
24-event chain. One byte-limit acceptance per language and fourteen rejection
controls per language exercise selection and resource checks. The remaining
1,062 observations exhaust all small local action choices in registered
one-token and two-token families. Each token symbol toggles local ownership.
One-token plans cover all three initial owners and all six anchor pairs on
lengths three and two. Two-token plans cover both tokens initially available
and one per lane, rotating anchors on lengths two and three. No model is
filtered by an implementation response.

The 1,402 configurations use 210 source file maps across Java, JavaScript,
TypeScript, TSX, ArkTS, Python, Go, Rust, C and C++. Shared source templates
and correlated schedules should not be treated as independent programs.
The 1,262 supported observations include 622 same-file and 640 separate-file
pairs. The remaining 140 controls stay in the denominator.

The score checks both anchor records, UTF-8 half-open ranges, lines, actions,
distinct lane blocks, initial owners, counts and outcomes. Every reported
word is replayed independently. Check full progress, owners, blocked lanes and
order against that replay. Require exactly one terminal proof per final
progress and joint order and one temporary-wait proof per affected lane.
Any legal representative is accepted. The preflight verifier challenged the
scorer with 13,590 deliberately modified answer records. None was accepted.

## First public run

The complete forward and warmed reverse records were byte-identical. Each
selection was repeated within its snapshot. The first responses were retained
before packaging the standalone protocol into a single importable module.
The consolidated module reproduced the ledger and both response files exactly.

| Unit | Exact | Required |
|---|---:|---:|
| Supported observations | 1,262 | 1,262 |
| Semantic refusal controls | 100 | 100 |
| Input-shape refusal controls | 20 | 40 |
| All configurations | 1,382 | 1,402 |
| Replayed terminal certificates | 2,458 | 2,458 |
| Replayed temporary waits | 1,246 | 1,246 |

The supported outcomes comprised 608 finish, 431 blocked and 223 mixed
observations. The order counts were 624 both, 209 before, 160 after and 269
unobserved. All controls avoided false acceptance. The public request parser
raised `ValueError` on 13-event lanes and on five initial token slots in all
ten languages. The follow-up diagnostic recovered `invalid or excessive
contract list` at all 20 positions. The frozen protocol expected a structured
unknown response. It records these as 20 interface discrepancies. They are
excluded from the clean-refusal count and remain in the total. No schedule
is inferred for an invalid request. This result does not establish a need
to increase any limit.

## Reproduction

Run from a checkout with the public analysis entry point. Each output file
must be fresh. The optional `--strict` flag exits unsuccessfully after saving
the response if any discrepancy occurred, including the 20 documented ones.

```sh
python -B -m evaluation.quality.drawing_schedules freeze --out ledger.json
python -B -m evaluation.quality.drawing_schedules candidate --out forward.json
python -B -m evaluation.quality.drawing_schedules candidate --out reverse.json --reverse --verify forward.json
python -B -m unittest discover -s tests -p test_quality_drawing_schedules.py
```

The companion evidence archive includes the original unmodified registration,
full first facts, independent diagnostics and a standard-library checker.

| Artifact | SHA-256 |
|---|---|
| Registered ledger | `e6056cb78367d0e3ec379aa7034f1321a69f3f5dbd0bdee471a3414dae4b2ccb` |
| Frozen manifest | `8fe20c5ca98064d374d745b8188ea16799b8422cdf8952dc72e00dd12f6f9917` |
| First analysis engine | `aa54cb77aaf3309c4d4dad389d97ccdd45418a6f28ad4c189cdd52b7374b6f9b` |
| Forward and reverse result files | `603950f560e551d664aff7ed08719bd7bf2fcb4c9abeb8ef653554123338067c` |
| Raw response map | `8bf5a56dabe18d5dd3cf8b68b7a1a8612e243a9199fbd940b87e1bffbeb850a0` |
