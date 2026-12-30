# Finite-state observations at a rehearsal step

## Contract

This is a conditional statement-graph fact for one function. It has no default
events or protocol. Supply `ProtocolContract(file, node, events, transitions,
initial, allowed, phase)` to `describe(flow, file, node, unit, contract=...)`.
The contract is immutable. Bind exact UTF-8 byte ranges in one parsed tree.
The selected node and the events must be in the selected function. A different
parse with matching offsets is insufficient.

* `events` is an ordered tuple of 1–16 distinct statement sites. A complete
  standalone call and its containing statement denote the same block. The
  same block cannot receive two event rows. Nested calls, arguments, tests and
  arbitrary expression fragments cannot stand in for a statement.
* State identifiers are integers `0..S-1`, with `1 <= S <= 8`. Each event has
  its own complete tuple of S destinations. On event i in state s, the next
  state is `transitions[i][s]`. Other statements preserve the state. Supply
  the initial state and a duplicate-free tuple of allowed states, possibly
  empty. Booleans cannot substitute for integers.
* With a statement selected, observe `before` on entry or `after` just after
  its event transition and before its outgoing edge. With the whole function
  selected, `exit` observes the merged ordinary exit after any return event or
  after falling off the end. Its source anchor is the zero-width end of the
  function. Its before and after sets coincide.

Every finite path from entry to the selected endpoint contributes an
observation, including subsequent visits across back edges. A call is an
atomic step with assumed ordinary continuation. A return advances any assigned
event once, then transfers to the exit. Break and continue likewise advance
their event before transferring. An observation inside a loop is possible even
if there is no path from the loop to a normal exit. Infinite executions add no
exit observation. Every conditional edge is an independent structural choice,
even for repeated guards and constant conditions. The result establishes no
runtime trace, feasibility, successful call, absence of exceptions or termination.

The sorted sets `before` and `after` include all endpoint visits. `states` is
the set for the requested phase. With at least one observation, `all` means
every member is allowed, `none` means none is allowed, and `mixed` means both
allowed and disallowed states occur. Empty observations give `unreachable`.
A malformed request, unsupported syntax or exceeded limit yields an incomplete
`unknown`, with reasons and no partial anchors, states, assumptions or paths.

## Independent registration

All exercises are authored here and remain inert text. Never import, compile
or execute the fragments. The nine renderings use JavaScript, TypeScript, TSX,
ArkTS, Java, Python, Go, C and C++. The selected classroom steps are assignments,
standalone calls and transfers. The same plans and sometimes the same text
occur under several grammars and contracts. These are correlated checks.

The oracle composes sets of (state, already visited) pairs over the plan
before consulting any parsed graph. For a sequence, propagate ordinary
continuations and retain return, break, continue and visit outcomes separately.
For a choice take the union. Starting with the incoming pairs, close each loop
head under the body's ordinary and continue outcomes. At a fixed point collect
its breaks, returns and visits. A tested loop also permits an immediate false
edge at each head. The no-test loop permits only a break to fall through.
Induction over syntax and completed laps makes this the least set of outcomes
of finite paths. Each head has at most 2S pairs. No fixed unrolling count is
used. Exit observations combine fallthrough and returned states.

There are 17 plans including a no-test loop, omitted in Python. Each gets a
one-event order projection, a noncommuting three-state table for all three
phases and a four-state table including marked transfers at exits and selected
transfer sites. Further exercises cover identical text at distinct locations,
the maximum event and state counts, and long witnesses. The registered
1,165 requests span 137 distinct source strings. Of 913 modeled requests,
2,143 distinct visits within requests require witnesses, including 670 repeat
visits. There are 28 mandatory abstentions per language. These cover malformed
contracts, stale trees, wrong sites or functions, partial locations and limits
on states, events, source bytes, graph size and total witness length.

| Observation | all | none | mixed | unreachable |
| --- | ---: | ---: | ---: | ---: |
| Before a statement | 80 | 45 | 179 | 18 |
| After its transition | 170 | 99 | 9 | 9 |
| Merged normal exit | 144 | 18 | 126 | 16 |
| Total | 394 | 162 | 314 | 43 |

The long-route controls have an optional observation before an eight-state
cyclic advance, then 150 ordinary steps per lap. The shortest first arrivals
require 0 through 7 completed laps. Repeat arrivals require 1 through 8.
Their combined routes need at least 64 × 150 blocks, over the 8,192-block
output budget. A four-state companion exercises the same syntax below budget.
No truncation is permitted.

## Scoring and comparison

The reference uses `Inspector.assess` with the existing `event_order` contract
on its exact overlap. A single marked predecessor moves either state to one,
the initial state is zero, the allowed state is one, and observation precedes
an unmarked statement. Compare its status and all prior/repeat pairs on 152
queries. The other 1,013 requests are outside that API comparison.

The candidate must match the independent status, both state sets, selected
phase, allowed-set result, assumptions and all file/line/byte anchors. For
each distinct incoming state and repeat flag require exactly one witness.
Audit block numbers against public `control`, check every edge from entry
to the endpoint and replay the original contract along the route. Verify
the pre-state, post-state and occurrence of any earlier endpoint. The graph
supplies witness coordinates only. Unknown controls require explicit reasons
and a cleared result. An immediate repeat must match the first answer. Retain
every malformed, missing, unstable, exceptional or incorrect answer in the
denominator.

| Artifact | SHA-256 |
| --- | --- |
| Inputs | `8834aa5807123719aaf33c3ef5acdf3bbbe49f903b5df49f6a6b86ac8df8c725` |
| Labels | `371843b1ffbbfe29301a36db528afa3610136de6b3bd1a2c433e7395dac3b17f` |
| Reference engine | `155ae25121c718f2f9a6d940e75f36a3ee3aa4a86efbe9aa4c1e357942d67e7c` |

Run one process at a time with an empty scratch directory in `D`. The
generator and scorer use only the standard library. The predictor consumes
the inputs alone. Repeat `predict` with `--baseline` on the reference engine,
using the same script and separate output paths. Seal responses before scoring.

```sh
python -B -m evaluation.quality.event_protocol freeze --inputs "$D/q" --labels "$D/y"
sha256sum "$D/q" "$D/y" evaluation/quality/event_protocol.py
python -B -m evaluation.quality.event_protocol predict --inputs "$D/q" --responses "$D/r"
sha256sum "$D/r"
python -B -m evaluation.quality.event_protocol score --labels "$D/y" --responses "$D/r" --out "$D/score"
python -B -m unittest tests.test_event_protocol
```

## Implementation and limits

The query shares the ordinary function, language, source and location checks
of `event_order`, using the unit's existing `control` graph. Incomplete CFGs,
nested functions, suspension, explicit exception handling, optional calls
and preprocessing outside that model remain unresolved. Source and CFG
limits include 16,384 file bytes, 2,048 function syntax nodes, 256 blocks
and 1,024 edges. Further construction and nesting limits apply in the CFG.
Block numbers are local to that graph. A selected function must map to entry,
and the exit anchor must match its end position. The synthetic exit has no
event of its own.

The search starts at entry with the supplied initial state and an unset
prior-visit bit. Each product vertex records a CFG block, its incoming state
and that bit. Observe at the target before setting the bit and propagate the
post-transition state on every outgoing edge. Induction on path length gives
the state and bit for each finite prefix. Two prefixes agreeing on all three
components permit exactly the same suffixes in this structural model. A
breadth-first search therefore retains every observation with one shortest
witness per incoming state and visit flag, including cycles. The two state
sets can differ in cardinality when the selected event merges inputs.

With V blocks, E edges and S states there are at most 2SV product vertices,
2SE edge traversals, and 2S output paths of at most 2SV blocks each. Graph
work is O(S(V + E) + W) time and O(SV + E + W) space after validation, with
W bounded by 8,192 output blocks in total. No protocol answers, paths or
caller data are cached in the shared graph.

## First observations

The reference and candidate used the same 0.19.0 source snapshot. Only
`jstring/event_protocol.py` was added to the engine for this check. The first
and independently replayed candidate response files were byte-identical.
All 913 modeled requests matched, including all 2,143 audited paths with
38,010 blocks in total. All 252 controls abstained. All nine long-witness
controls reported witness exhaustion without partial output. Python had
125 checks and the other eight languages had 130 each.

| Run | Equivalent order projection | Full protocol | Timed calls | First calls combined | Predictor wall |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reference | 152/152 | — | 152 | 64.853 ms | 120.017 ms |
| First candidate | 152/152 | 1,165/1,165 | 1,165 | 157.548 ms | 637.014 ms |
| Independent replay | 152/152 | 1,165/1,165 | 1,165 | 163.640 ms | 635.045 ms |

Times are from single-process runs. The reference used public assessment.
Candidate first-call timing used the direct API with lazy CFG construction.
The candidate predictor wall time includes snapshot construction, repeats
and public control lookups for the witness audit. These costs differ. The
numbers do not estimate a speedup or the frequency of any runtime behavior.

| Artifact | SHA-256 |
| --- | --- |
| Frozen script | `d08ac433377cd97f39fa2ca9fb7778b1ed979161a0a7fae12e0f9afff4580594` |
| Reference responses | `ee08f77e4018f3b3d9fee17b42bb37a4c9e7e1f32fe8e0ea96553d2f233ab1f2` |
| Candidate engine | `a331b9c15307e3ce43aee6c650a73bf08e19ae0a5659ba5e0e68e85c071f9aea` |
| Candidate module | `c6de9210a962337b8d30e8fd35fb477a7f6ab47be99ea48532dc023ec2c25c22` |
| Candidate responses | `db3b8e6f6426a3ce7db0224f99a5c77cf8bb49c97e8a9091fb117641c864eaa9` |
| Candidate score | `bd6b8c0bffc0c4ff598c307ca361fbae7a874eead0a976b094030fdb80e1d0eb` |

Two supplementary checks sit outside the registered denominator. The tests
checked 64 edge subsets on two statements and an exit, each with 16 pairs
of two-state maps. Boolean matrix transitive closure agreed on all 1,024
observations. A JavaScript timing exercise used a tested loop around one
eight-state cyclic advance, then 251 ordinary assignments and a final unmarked
statement. On 256 blocks and 256 edges, 51 warm calls returned all eight states
with a median of 698 µs and a 95th percentile of 750 µs. One extra assignment
exceeded the graph budget and returned an incomplete unknown.
