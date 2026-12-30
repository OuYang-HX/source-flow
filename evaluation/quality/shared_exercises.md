# Two drawing lanes and a common publication boundary

These original classroom texts contain only empty drawing procedures and
inert calls to a single zero-argument marker. A caller supplies a closed
mathematical event contract, including every event role and resource
identity. The snippets are never compiled, imported or executed. The
results establish no threading behavior of any source language, process,
framework or application. They do not estimate defects or security impact.

## Exactly three conditional questions

The descriptions come from the MITRE 5.1 catalog. They have different
preconditions, evidence and disjoint source shapes.

* [362](https://cwe.mitre.org/data/definitions/362.html) requires temporary
  exclusive access. The west brush declares a stroke with separate opening
  and closing steps. An east brush changes the *same* board in one atomic
  step. Both lanes attempt coordination. Query the opening and closing
  separately against that same change. A positive requires one **returned
  complete word** showing the change strictly inside the stroke. A negative
  requires either change before opening on all maximal schedules or closing
  before change on all maximal schedules. One-sided projections with both
  orders possible cannot establish this relation by themselves. In the
  marginal-order control, even the independent enumeration finds no
  interference, but neither public pairwise order is universal. This remains
  an unscored evidence limitation. No inference is made from the absence
  of an overlap in a sample of returned words.
* [821](https://cwe.mitre.org/data/definitions/821.html) requires a one-way
  palette handoff. The painter must publish an edition before the other
  participant samples that edition. Both lanes explicitly attempt
  synchronization. A misdirected or mistimed signal may permit a sample
  before publication. A positive requires a returned maximal word with
  exactly this inversion. A negative requires the engine's complete
  publication-before-sample order. There is no protected stroke or joint
  copy comparison in this family. Cases with no coordination attempt,
  unrelated palettes, no order requirement or incomplete joint progress
  are controls. In particular no missing-synchronization or deadlock
  classification is transferred from the prior 820 or 833 exercises.
* [1250](https://cwe.mitre.org/data/definitions/1250.html) concerns two
  independent display components required to keep local copies of the same
  mathematical shade. The two public copies start equal. Each component
  buffers a private draft from that common edition using only its listed
  integer deltas. All earlier draft states are invisible. When both lanes
  finish, an external publication boundary exposes the two local results
  together, without transforming them. They must agree at that boundary.
  Require complete finish for every schedule, an actual terminal word,
  and a singleton `event_balance` exit proof for each distinct component.
  Compare only those two measured values. Different values give a concrete
  mismatch, identical values prove equality at this boundary since no
  participant can modify the other draft. Unknown writers, intervening
  visibility, different editions or unequal starting points are outside
  the contract. No conclusion about intermediate reads, convergence,
  messaging or general distributed consistency follows.

[567](https://cwe.mitre.org/data/definitions/567.html) is excluded.
These contracts do not independently establish actual multithreaded data
sharing or a program variable's possible values under such access.
A timing window and two independent terminal balances cannot establish
that extra premise. There is no additional label for this condition.

## Scope and denominator

| Condition | Deviation per syntax | Conforming per syntax | Guards per syntax | Complete comparison words per syntax |
| --- | ---: | ---: | ---: | ---: |
| 362 | 4 | 4 | 6 | 113 |
| 821 | 4 | 4 | 5 | 58 |
| 1250 | 4 | 4 | 5 | 64 |

Across ten renderings the fixed denominator is 400 questions on 80 unique
texts with 820 required positions. It contains 120 deviations, 120
conforming controls and 160 protected questions including 40 invalid lane
registrations. The 2,350 comparison words include 820 differing words.
These are repeated renderings of 40 abstract plans. Words, locations and
renderings are not independent field observations.

The original project matrix must mark a cell `open` before it can be added.
For 362 the catalog explicitly names Java, Python, C and C++. The other
renderings in JavaScript, TypeScript, TSX, ArkTS, Go and Rust are marked
separately in the report. They show transport of the given event model
only, including where a language need not have threads. SQL is out of
scope. No language cell is derived by category inheritance.

## Independent registration and replay

The paper truth uses handwritten directions plus a cross-check by
enumerating the combinations of positions for the first lane in a word
of both lengths. A prefix cannot borrow a held ticket or return another
participant's ticket. At a blocked next letter, discard that word unless
no step is enabled. Deduplicate maximal blocked prefixes. For checking the
engine's graph counts only, project each reachable prefix onto the two
progress indices and the observed order of the selected pair. The paper
domain is bounded at twelve steps combined. Invalid registrations receive
no mathematical classification. One deliberately oversized routine has
thirteen statements and a twelve-event contract. The other invalid
controls reorder, repeat or omit sites.

1. The shared `classroom_positions` interface uses ast-grep 0.51.4 and the
   registered ArkTS grammar. Twenty selectors identify ordinary function
   and call kinds, without matching a role, name, ticket or answer. Require
   every designated routine and event to match a half-open UTF-8 interval.
   Retain additional unlabelled positions separately.
2. Each pair of distinct routines starts once. Ordinary events, ticket
   acquisitions and returns are indivisible. A positive action takes its
   numbered ticket when free, a negative action returns that same ticket,
   and zero changes no ticket. Initial owners 0, 1 and 2 denote free,
   west and east. All progress is in lexical order. Returning normally has
   no implicit effect on held tickets. There are no hidden steps, other
   participants, reentry or exceptions. Only the explicitly declared
   mathematical drawing action happens at a marked event.
3. Query public `control`, `interleavings` and, for local drafts only,
   `event_balance`. Verify both certified entry-to-exit chains, each
   marker's location, block and action, all selected endpoints, summary
   orders, graph sizes and every returned schedule and temporary wait.
   Replaying a returned word checks each letter and final ownership.
   Separately check every local balance event and the complete local
   witness to the exit point. Shade values stay within [0, 32].
   The change at each event may have either sign.
4. The judge's policy functions receive only explicit premises and
   checked public observations. They neither search for schedules nor
   calculate any local balance. The independent labels are used to
   reject incorrect evidence or answers. A missing mechanism cannot be
   replaced by a paper answer. Require all maximal schedules to finish
   for any comparison. Keep refusals, incomplete evidence, unsupported
   guards, overstated results and missing positions separate. Every
   positive cites the actual query and terminal index in the recorded
   response. A negative specifies its universal basis. Require both exact
   directions, no incorrect decision or proof, and stable replay for an
   addition. All questions stay in the review queue. `positiveMissed`
   and `negativeRetained` reflect that retention, including unknowns.

## Reproduce

Set `AST_GREP` and `CWE_GRAMMARS` as for the project's existing classroom
panels. Use new output directories. The canonical registration SHA-256 is
`c25a042057611a5007d840aeca33bcd7c2e99e33a0f442d450b82967dc2c9384`.

```sh
python -B -m unittest discover -s tests -p test_shared_exercises.py
python -B -m evaluation.quality.shared_exercises freeze fixed
python -B -m evaluation.quality.shared_exercises run measured
python -B -m evaluation.quality.shared_exercises verify measured
```

The suite-facing interface is `freeze()`, `manifest()`, `population(q)`,
`collect(inputs)`, `observe(q, reverse=False)` and `tally(answers, hits)`.
The standalone run saves both orders, immediately repeated observations
when they differ, positions, scores and separate timing counters. Each
pass caches up to twelve single-file Inspectors. The reverse pass reverses
questions, fact order, both boundary queries and both local observations.
`verify` grades saved answers offline without making new observations.
