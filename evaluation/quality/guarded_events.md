# Boolean parameter correlations in event protocols

## Registered protocol

Each input is inert classroom drawing text. There are 196 grammar-specific
snapshots, 148 distinct source texts and 20 shared semantic plans plus
language-specific controls and a loop-else case. The same plan in multiple
grammars measures portability. These are correlated exercises. Multiple
input vectors, target revisits, repetitions of a query and edits are never
counted as additional exercises. No fragment is compiled, imported or run.

| Grammar | Determinate | Must stay unknown |
| --- | ---: | ---: |
| Java, Go, C, C++, TypeScript, TSX, ArkTS, each | 20 | 4 |
| Python | 21 | 4 |
| JavaScript | 2 | 1 |
| Total | 163 | 33 |

The combined inputs, labels and edit tracks are pinned to SHA-256
`b529a170710f0cf0e9d05f6f82ed6898495c8fc73e0f5f5f6a436823baffdac2`.
The baseline engine is
`a51880453156d741d4373f638510ba521f94eedca3baef08a105396be43f5b53`.

A plan renders atomic statements and guards, with exact UTF-8 half-open
positions. Its answer is written by hand as one finite word or one prefix
and repeating period per Boolean input in declaration order, false first.
Letters identify specific statements. A dot represents the ordinary function
exit, including a return. An asterisk introduces a nonterminating period.
The oracle applies the contract's transition rows to these words, retaining
every observation through the first repeated pair of protocol state and
earlier-visit flag at a period boundary. No engine graph or predicate
interpreter supplies the labels.

Measure one explicit protocol in each snapshot. The initial state, event
positions, transition table, accepted states and before, after or exit phase
are unchanged between the reference and the candidate. The reference
`event_protocol` allows independent outcomes on every branch. Compare its
reachable triples (before, after, repeated) to the feasible set and report
proper supersets and missing visits separately. It has no Boolean binding
contract. Record reference answers for controls outside the narrower model.

For `guarded_events`, demand exact triples, states, status, anchor positions,
parameter locations, domain and reached-input counts. A witness identifies
the input vector, the number of distinct inputs supporting its triple and a
valid entry-to-target block route. The public ordinary control graph audits
the edges and maps block IDs to statement positions. All atomic visits and
jumps on that path must match the independently specified word for the
reported vector. Empty support is unreachable. A guard control passes only
when the answer is incomplete, with a reason and no residual state, witness
or reachability claim. These include unconfirmed types, mutation, parameter
escape and exceeding the input budget.

Compare all 24 updates in eight edit tracks with fresh snapshots. Recheck
all 32 saved versions after the last edit. Repeat the inventory in reverse
order. Keep errors, missing grammar support, incorrect witnesses and
unaligned reports in the denominator. Measure cold construction and queries
separately from repeats. The subsequent graph audit is outside those timers.

```sh
python -B -m evaluation.quality.guarded_events freeze --out inventory.json
# Baseline checkout
python -B -m evaluation.quality.guarded_events baseline --out baseline.json
python -B -m evaluation.quality.guarded_events baseline --reverse --out baseline-reverse.json
# Candidate checkout
python -B -m evaluation.quality.guarded_events candidate --out candidate.json
python -B -m evaluation.quality.guarded_events candidate --reverse --out reverse.json
python -B -m unittest discover -s tests -p test_guarded_events.py
```

## API and supported subset

The typed entry point is
`describe(flow, file, node, unit, contract=ProtocolContract(...))`.
Use the existing `jstring.event_protocol.ProtocolContract` with the same
event tuple, total transition rows, initial state, allowed states and
observation phase. The public adapter can share the `event_protocol`
contract shape and dispatch `fact="guarded_events"`. During independent
development the runner calls the module directly. Once registered it
selects `Inspector.assess` automatically.

The report preserves `before`, `after`, `states`, `phase`, `status`,
`events`, `target` and `witnesses`. It adds parameter coordinates in
declaration order, `inputCount` for the full Boolean domain and
`reachedInputs` counting distinct vectors with a finite visit. Each witness
includes a concrete Boolean `inputs` vector, its entry-to-target block
sequence, the transition, a repeat flag and `supportCount` for the number
of vectors that can witness that triple. One vector can support several
triples during a loop. The statuses all, none and mixed compare the chosen
state set with the allowed set. Unreachable means no finite visit, including
a normal exit that no vector reaches. No eventual arrival is implied.

The model accepts up to six ordinary, named Boolean parameters, with simple
ASCII identifiers, no writes and no aliases or escapes. Java uses primitive
boolean, Go uses unshadowed bool, C uses _Bool and C++ uses bool by value.
Python requires a direct bool annotation on a top-level function and a
stable built-in name. TypeScript, TSX and ArkTS require primitive boolean
annotations. JavaScript is limited to functions without parameters and
constant predicates. Runtime arguments must match the annotations, an
explicit premise particularly relevant to [Python type hints](https://docs.python.org/3/library/typing.html).
Go package bindings are checked across supplied files. The current Go
subset rejects imports. C and C++ exclude preprocessing. C true and false
require unambiguous spelling in the snapshot.

Conditions allow parameter reads, Boolean constants, parentheses,
negation, conjunction, disjunction and equality or inequality. In C, the
constants 0 and 1 are also available. The Boolean masks follow ordinary
[Java](https://docs.oracle.com/javase/specs/jls/se25/html/jls-15.html#jls-15.23),
[Go](https://go.dev/ref/spec#Boolean_types) and
[C++](https://eel.is/c++draft/expr.log.and) conditions on primitive values.
Both operands must belong to the pure subset. Visits inside a short-circuit
expression are not events. Supported statements include ordinary control
transfers, some local literal initializations, and direct standalone
zero-argument marker calls under an explicit assumption of normal,
side-effect-free continuation. The model does not infer what any call
means. It rejects ambiguous storage, calls in conditions, closures, updates,
unproved effects and unsupported control. Python while-else, simple
pre-test loops, post-test loops and explicit breaks and continues use the
existing statement graph when supported.

### Algorithm and costs

Bit i represents one full input vector. Each branch has complementary masks
for its true and false edges. Breadth-first traversal tracks the current
block, protocol state and target-history flag. At each vertex, propagate
only the input bits not previously seen there. The original mask travels
along the entire path. No join invents a new input valuation. Each queued
group has one parent chain, so a concrete witness is recoverable even when
several histories reach a common state. Termination of the exploration
follows from a finite product of blocks, states, repeat flags and input
vectors. It requires no loop unrolling assumption.

The inherited protocol limits are 16 events, eight states, 256 blocks,
1,024 edges, 16 KiB per file and 2,048 function syntax nodes. This query
allows expression depth 24, up to 16,384 queued mask groups and 8,192
returned witness block positions in total. A budget failure clears the
entire answer. A snapshot cache shares parameter coordinates and edge
masks across contracts on one function, capped at 64 entries and a weight
of 4,096 blocks. Returned lists and coordinates are detached. Only the
requested file label, locations, protocol states, Boolean choices and block
numbers are exposed as evidence. No source text or identifier spelling
is returned by the fact.

## Recorded results

The fixed independent-outcome reference agreed on 49 of the 163 closed
queries. The other 114 had strict supersets of feasible visit triples.
It missed no feasible triple. In total it retained 349 triples on those
positions. The guarded implementation retained all 235 feasible triples.
All 163 closed answers matched the oracle, with 73 all, 24 none, 49 mixed
and 17 unreachable. All 33 controls returned unknown.

| Reference status | Guarded status | Closed queries |
| --- | --- | ---: |
| mixed | all | 65 |
| mixed | none | 24 |
| mixed | mixed | 49 |
| all | unreachable | 17 |
| all | all | 8 |

The first candidate and revised candidate gave identical frozen responses,
including the reverse run, all 24 cold-vs-updated comparisons and all 32
unchanged historical results. After the first run, two additional C probes
showed that the grammar can tokenize reads of global identifiers named true
or false as Boolean constants. The revised implementation checks the file's
C Boolean binding context and withholds both results. An unrelated name
restriction on Java Boolean parameters was also lifted. Ten tests passed,
including differential checks on 256 pairs of four-vector masks and
explicit exploration and path evidence budget tests.

| SHA-256 | Digest |
| --- | --- |
| Baseline observations | `7a14c753f0bc8008acef0044717b0655a4bd31639ecb74e672dbcd42723f9c00` |
| First candidate engine | `a62bda960195853e9e9974a77e4a13181717285cb68b8a91e38197714a1454d7` |
| Revised candidate engine | `5b6746fe478bb584e04fae95704b82e8ebcf22f860ccc42f2a2f6f935869d56e` |
| First and revised observations | `cca590b16bc0040d5bbadc857213f7135bd0aa1e29576f4b36d751b176d82601` |

Single-core Linux totals for 196 new snapshots plus query, then repeated
queries in the same views, were 83.721 and 12.547 ms for the reference,
110.910 and 10.821 ms for the revised candidate. Reverse candidate totals
were 109.688 and 10.868 ms. These measurements compare public reference
dispatch with the independent candidate entry before integration, include
first-use costs and do not establish a throughput guarantee.
