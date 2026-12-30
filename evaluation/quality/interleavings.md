# Two finite event sequences

## Registered model

This experiment uses only synthetic drawing routines and empty helper
declarations. Source text is parsed and never executed, compiled or
imported. A contract supplies two independent entries and every atomic
event in each routine, in order. The selected statement belongs to the
first lane. Its peer belongs to the second. The two functions can reside
in one or two snapshot files of the same language. A repeated call spelling
does not imply an action. Only the given positions and annotations matter.

Assume normal completion of each ordinary step, no effects outside the
declared token changes, two independent entries and no external steps.
Each token has one stable identity shared by both lanes. At each step pick
any enabled lane. A maximal schedule ends exactly when neither lane can
advance. Every transition advances one lane, so no fairness, timing or
scheduler policy is needed. This is a hypothetical exercise. No runtime
or library behavior is inferred.

- `initial` has zero to four owners. Use 0 for available, 1 for the
  selected lane and 2 for the peer lane.
- `action` 0 is ordinary. Positive k takes token k if available. Negative
  k returns token k to the common pool. Token numbers start at 1. Each
  lane must be internally consistent with its initial holdings. Repeated
  acquisition by the holder or a return by a nonholder is unsupported.
  Finishing does not return retained tokens.
- Each lane supplies 1–12 consecutive ordinary no-argument calls occupying
  its entire body. The old statement graph must certify one path, all
  blocks reachable exactly once and the requested event order. Reject
  ambiguous, duplicate, partial, omitted, reordered or foreign anchors.
- `status` is `finish`, `blocked` or `mixed` over maximal schedules.
  `order` is `before`, `after` or `both` for schedules visiting both
  anchors, and `unobserved` when none does. An unfinished lane may have
  already visited its anchor. A blocked ending requires at least one
  unfinished lane and no enabled move. A temporary wait is a different
  observation, with the other lane able to advance.

The explicit request has fields `peer` with file, start, end, `lanes`
with two arrays of start, end, action records and `initial`. The first
array belongs to the query file and the second to the peer file. All
coordinates are UTF-8 half-open byte ranges. The direct entry point
accepts `InterleavingContract(file, node, peer_file, peer, lanes, initial)`
where lanes is a tuple of two tuples of (Node, int) pairs and initial is
a tuple. No ordinary query implies a contract.

## Independent labels and scoring

The reference enumerates all words that preserve both event orders by
choosing where the first lane occurs. It replays prefixes with token
owners, counters and a visit log. A prefix ending before an unavailable
next letter counts as maximal only when no lane can move. Counts include
distinct progress pairs with the observed order, and their distinct edges.
Only the registered small words are enumerated. A 12-by-12 upper boundary
is a separate implementation test with closed-form expectations.

There are 17 model plans and 12 unsupported controls, each rendered in
Java, JavaScript, TypeScript, TSX, ArkTS, Python, Go, C, C++ and Rust.
The 290 contract observations cover 150 unique file maps, 120 distinct
source-text tuples. Repeated templates and schedules are correlated and
supply no additional independent samples. The 170 supported plans include
90 same-file and 80 separate-file observations. They require 90 finish,
40 blocked and 40 mixed results. Order totals are 20 before, 40 after,
90 both and 20 unobserved. There are 310 distinct terminal observations
and 210 temporary waits. Keep the 120 controls in the denominator and
require a clean unknown result for each.

Require every event coordinate, action, distinct block per lane, both
anchors, exact outcome and graph counts. Replay one schedule per terminal
progress/order combination and one nonterminal wait per affected lane.
The schedule consists of lane numbers 1 and 2. Check owners, progress,
blocked lanes and joint order on each replay. Reject missing, extra or
illegal proofs and unstable repeated answers. Run both traversal orders.
The old event_order comparison covers 730 adjacent pairs and the 90
same-file cross-function queries only. Its single-file predecessor cannot
designate a separate-file peer. It has no schedule or token input. The
120 unsupported controls have no baseline score.

| Artifact | SHA-256 |
| --- | --- |
| Inputs | `acdcdd77b983b109b7923a93d89c3691d10dd91dce1661c31a75b3a59166fa8c` |
| Independent answers | `4e1598ae1c324ea63f5e2c9e76958fd9d4d7c4a71bc1f695cfc2f38faf011613` |
| Baseline engine | `1b7f630421b380c75adb90bf5479c019b67be405299dbe5751c729703144f8a9` |

## Reproduction

Use fresh output files. The candidate runner uses the standalone entry
until the fact is registered in Inspector, then uses assess.

```sh
python -B -m evaluation.quality.interleavings freeze --out inventory.json
# Baseline checkout
python -B -m evaluation.quality.interleavings baseline --out baseline.json
python -B -m evaluation.quality.interleavings baseline --reverse --out baseline-reverse.json
# Candidate checkout
python -B -m evaluation.quality.interleavings candidate --out candidate.json
python -B -m evaluation.quality.interleavings candidate --reverse --out reverse.json
python -B -m unittest discover -s tests -p test_interleavings.py -v
```

## Implementation and limits

The module reuses the statement grammar, event anchors and ordinary CFG
from event_order. Each body needs one edge sequence from entry through
all the specified markers to exit. Only simple parameterless routines
and direct, standalone no-argument calls qualify. Unsupported declarations,
control flow, extra statements or omitted anchors yield no schedule
claims. A call and its enclosing statement may denote the same event.
The anchor in the request must match the chosen spelling's exact span.
The result concerns only the abstract steps the caller designated. No
call resolution, thread execution or effects of the displayed code are
modeled.

Each lane's own prefix fixes exactly which tokens it holds. Precompute
those masks and reject impossible local actions. The breadth-first search
retains two progress counters and the order once both anchors are observed.
If one anchor alone ran, the counters identify it. After both ran, the two
orders must stay separate even when the counters coincide. Each edge
increments exactly one counter. This bounds the search by 338 states,
676 edges and 24 steps per witness. Stop without a result above 96 terminal
proofs. The waiting list holds at most one feasible prefix per lane while
its peer could move. It gives no promise of eventual release.

A per-snapshot cache retains at most 64 certified syntax chains. It never
retains a caller's schedule, token annotations or answer. The inherited
event bounds are 16384 bytes per source file and 2048 syntax nodes per
selected function. The tests use private cache size and search helpers
for boundary checks in addition to the standalone query.

## Measurements

Both baseline traversals confirmed 730 of 730 adjacent statements. All
90 same-file cross-function queries were unknown. The other 80 supported
contracts crossed files. Baseline response SHA-256 was
`1fbe36bcd1cece8f773c335b6f50499232b2c9725b4285522f2e7544b8d9e147`.

The first standalone module run and reviewed forward and reverse runs
agreed field by field on the 290 registered observations. All 170 supported
answers matched, and the 120 controls retained unknown status. All 310
terminal schedules and 210 waiting prefixes replayed successfully. The
review also admitted ordinary C and C++ parameter-list spacing, static or
inline declarations, Python's explicit None result and exported script
functions. Neither inputs nor scoring changed.

| Artifact | SHA-256 |
| --- | --- |
| First standalone engine | `3467edd4c7199654da722b8f0b0ebd3a6b144d4407550655615c2ccfa572432e` |
| Reviewed standalone engine | `62df88d0b2a6006f986bc56fcc1a8ddc50d45ba859ed60aa0e984548dcaf02d8` |
| Candidate responses | `78a93f992a522e72b23b5f359e5c511cb4eb0233d2999215e60d134253372077` |

Observed single-core Linux totals, in milliseconds. New snapshots include
Inspector creation. The two protocols query different numbers of facts.

| Run | New | Repeated |
| --- | ---: | ---: |
| Baseline, 170 observations | 110.603 | 27.572 |
| First module, 290 observations | 107.696 | 12.122 |
| Reviewed module | 114.217 | 12.513 |
| Reviewed reverse | 113.749 | 13.701 |

Further checks compared 192 independent two-step one-token configurations
against the word enumerator, exercised stale and removed peer files and
validated cache eviction. For 12 ordinary events in each lane with both
first events selected, the two axes contain 25 distinct cells and the
interior has 144 cells with two possible orders each. All 313 states and
576 edges matched. Twenty repeated queries for that grid had median
0.274 ms and maximum 0.322 ms on the same machine. These measurements
describe this implementation and these synthetic inputs only.
