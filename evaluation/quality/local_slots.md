# First reads and incoming definitions at local slots

## Registered experiment

The query selects a single destination identifier at a completed direct write.
Use half-open UTF-8 bytes in one supplied source. Ask which reads can be
first on a structural continuation, which continuations can terminate unread,
and which definitions of **that same declaration** may reach each first read.
A reader at a branch join may also have incoming definitions from paths that
bypass the selected write. The analysis does not assert that those paths are
feasible. A parameter definition at entry may be one such alternative.

This is a self-authored, non-executing layout exercise. No upstream sample,
external program, source-dependent rule, diagnosis or deletion assumption
enters selection. Ordinary built-in scalar behavior and otherwise well-formed
synchronous source are premises. The original local_uses contract for literal
short-circuiting, independent nonliteral decisions, lexical reads and unread
cycles applies. An assignment's right-hand side precedes the selected store.
Both a read and an unread continuation give `may`. Read-only continuations
give `must`, and only unread continuations give `never`. No evidence or an
unsupported operation gives `unknown`.

### Declaration and scope

* [Java definite assignment](https://docs.oracle.com/javase/specs/jls/se21/html/jls-16.html)
  permits separating a declaration and a later assignment. A local cannot
  hide a live parameter in Java. Distinct sibling blocks can reuse names.
* [Go declarations](https://go.dev/ref/spec#Variable_declarations) can
  introduce zero values. An [ECMAScript lexical declaration](https://tc39.es/ecma262/multipage/ecmascript-language-statements-and-declarations.html#sec-let-and-const-declarations)
  can initialize to undefined. `withoutInitializer` is purely syntactic.
  This profile requires explicit definitions on every incoming path to a
  read even in these two cases. It does not infer a universal unbound state.
* [Python bindings](https://docs.python.org/3/reference/executionmodel.html#binding-of-names)
  use the enclosing function for ordinary local assignments. A declaration
  position is the binder's representative, including a first assignment in
  one branch. Parameter annotations alone do not ensure exact built-in values.
* Native translations use elementary scalar stores, tests and returns.
  [Rust variables](https://doc.rust-lang.org/reference/variables.html) selected
  for reassignment are mutable. No native arithmetic, reference escape, call,
  object lifetime or preprocessing behavior is assumed safe by the fact.

### Oracle and denominator

[The script](local_slots.py) shares only the old neutral source renderer and
evidence helpers. New hand markers precede the lexical declaration (`~`),
selected store (`@`), first reads (`!`), overwrites (`$`) and additional
definitions reaching each such read (`^`). The generator removes markers
before parsing. The supplied exit and cycle labels are independent of
analyzer control-flow graphs. The positions of every marked identifier are
computed directly from the rendered bytes. No first-read evidence is inferred
from static source order. Distinct languages and repeated branch translations
are correlated.

The fixed denominator is **316 queries**, comprising 90 must, 39 never, 96 may
and 91 required refusals. The 225 eligible selections include 142 parameter
writes and 83 local writes. There are 73 exercises with multiple incoming
definitions at the same read. The ten dialects are Java, JavaScript,
TypeScript, TSX, ArkTS, Go, Python, C, C++ and Rust. Guards cover selecting a
read or a declaration without a value, hidden bindings, missing assignments,
invalid overlapping declarations, immutable writes, unsupported effects and
the distinction between 64 and 65 incoming links. The 64-link input budget
is per answer, in addition to the old first-event and work bounds.

### Scoring

Freeze the script, input ledger, expected evidence, and registration text
before implementation. Replay the old public local_uses, obligations, uses
and use_paths with ir and reaching on each selection. Preserve raw answers
in two fresh process orders, each with immediate repeats. Record direction
and event-set agreement for each older contract, including the union. These
older matches alone do not establish slot provenance. For a new full proof
check exact declaration, completed write, first reads, overwrites, other
terminals, binding kind, source initializer flag and all incoming locations.
Independently join their file coordinates, slot, block, definition and use
IDs to the old public IR and reaching answer. Each incoming set must match
the complete recorded reaching list. Unknowns on eligible queries remain
unresolved. Wrong directions, evidence mismatches, partial refusals, accepted
guards and nondeterminism are failures. Keep losses relative to the old union
and gains relative to both local_uses and that union.

Time direct queries after creating the Inspector, parsed node, flow and unit,
with graph construction still lazy. Use one warm-up and five timed passes
alternating the old and new query order. Report medians of the per-pass
totals for cold, immediate repeat and output bytes. Timing and scoring use
separate processes. The previous local_uses exercise panel is a supplementary
compatibility check, separate from the new denominator.

| Registered artifact | SHA-256 |
| --- | --- |
| Script | `0e5e7cdbef421754df7707f019109ebb2d8af0ef9f6de501a99d97f3e2e03d56` |
| Inputs | `adf579610856a5e16f27f0e2029715384c1db315389cfebee008fbb2630ccf0b` |
| Labels | `e46cdb4f3d5192ccf7c1e4b2d55d38d1c043ba8a4bc227fc0120dfa19d0fc355` |
| Full ledger | `23762fb58140ada1fbce3ee08d9f5d0a12b14ceb98cccbf8f8a97631a7066e2f` |
| Prior engine | `b93c403522713bf1df3c4416c27c50ba79807edf4ca8316bc7d29eefe8c98e90` |

```sh
python -B -m evaluation.quality.local_slots freeze ledger.json
python -B -m evaluation.quality.local_slots old old.json --lock ledger.json
python -B -m evaluation.quality.local_slots old old-r.json --lock ledger.json --reverse
cmp old.json old-r.json
python -B -m evaluation.quality.local_slots typed first.json --lock ledger.json --old old.json
python -B -m evaluation.quality.local_slots typed reverse.json --lock ledger.json --old old.json --reverse
cmp first.json reverse.json
python -B -m evaluation.quality.local_slots time cost.json --lock ledger.json
python -B -m unittest discover -s tests -p test_local_slots.py
```

When the optional dispatcher is available, replace `typed` by `public`
with new output files and compare the same report byte for byte.

## API and limits

`jstring.local_slots.describe(flow, file, node, unit)` accepts an exact
destination identifier. The returned `local-write-uses` report retains the
old status and event structure. `bindingKind` distinguishes a parameter
from a local. `declaration.withoutInitializer` records a source declaration
without an initializer, excluding parameters and Python implicit binders.
`firstUses[i].reachingDefinitions` lists same-slot definitions in byte order.
Each includes file, line, byte range, slot, block, ID and kind. The IDs are
local to the function graph. Only the supplied file key and structural
metadata appear. No source name, expression text or scalar value is copied.

For example, a selected write in one arm can have a mandatory first reader
after the join. That reader may receive the original parameter when the
other arm runs. Incoming lists use the unrefined statement graph, including
structural paths that a literal test might rule out in the first-read walk.
Treat them as candidates. Repeated spellings alone never establish an edge.

The query shares the existing scalar grammar, lexical bindings, ordered
instructions, may-reaching fixed point and first-event traversal. It adds
direct parameter rebinding, handling of declarations without initializers
and the bounded join. A parameter declaration itself is outside the query.
Compound parameter updates, named Go results, implicit reads of language
defaults, nonmutable Rust reassignments and uninitialized reads are outside
the contract. A bare declaration encountered on a subsequent loop iteration
cannot provide an explicit overwrite witness. Any unresolved part clears
the whole report. The scope restrictions of
[local_uses](local_uses.md) still apply, including 16,384 source bytes,
4,096 syntax nodes in the unit and at most 64 first events. Incoming
definition records have an independent aggregate cap of 64. The validation
and residual walk share 8,192 work units. A private unit index stores only
definition lookups, parameter membership, entry reachability and the
remaining work budget. It does not relax the original query's cache.
No code is loaded by placing the optional module in the package alone.

## First results and audit

| Dialect | Eligible | Guards | Prior local_uses events | Prior union | Joins | Full proofs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Java | 22 | 10 | 3 | 20 | 8 | 22 |
| JavaScript | 23 | 10 | 4 | 23 | 7 | 23 |
| TypeScript | 23 | 10 | 4 | 23 | 7 | 23 |
| TSX | 23 | 10 | 4 | 23 | 7 | 23 |
| ArkTS | 23 | 10 | 4 | 23 | 7 | 23 |
| Go | 24 | 9 | 4 | 22 | 8 | 24 |
| Python | 17 | 7 | 3 | 10 | 7 | 17 |
| C | 23 | 8 | 4 | 21 | 7 | 23 |
| C++ | 24 | 9 | 4 | 22 | 8 | 24 |
| Rust | 23 | 8 | 4 | 21 | 7 | 23 |
| Total | 225 | 91 | 38 | 208 | 73 | 225 |

All 91 guards returned empty unknowns. Of the 225 in scope, 187 complete
results were additional to local_uses. The older union included 189 event
matches from obligations and 95 each from uses and use_paths. There were
17 beyond the union, including short-circuit cases and conditional
continuations after Python parameter writes. The four ECMAScript dialects
had no extra matches beyond that union. No previously matching event set
was lost. These are measurements on the generated grammar only.

The first results were retained. A subsequent direct-API check found an
exception for missing flow context. The final function refuses that input.
The Go check now distinguishes named results from a plain type in
parentheses. The 316 answers and scores remained byte-identical. Independent
regression checks found all 331 older local_uses directions and event sets
unchanged. The 10 new tests and 11 previous local_uses tests passed.

| Artifact | SHA-256 |
| --- | --- |
| Registration prefix through the public-mode paragraph and its newline | `f4297f662a8452c23800443436f6bd09994646d8bd982e8427685689f5d69db3` |
| Old report, both orders and prior-fact replay | `05273ed4a3226de86907780defd83579536d0ff9f0f7aebd4a2d119054b437f3` |
| First implementation | `c099467c69b1f3baf2509f3626e24425634dc23d10bd37e7291b1f65c1e31098` |
| Final implementation | `a5e86b282eff3858cd5b58029063ad0da9a7d532877ab2e98c0f77611f14fd31` |
| First and final reports in both orders | `245d0a383fb3c455c3c3178c72be050122c92cf5ecbf38bc78f6825fbef6e788` |
| Supplementary 331-case answer map | `8e3a561f3a59d9661d0c32cedffda04e8b4134780137794ca024c228b52676bd` |

### Direct query cost

| Fact | First, ms | Repeat, ms | JSON bytes |
| --- | ---: | ---: | ---: |
| local_uses | 84.294 | 18.725 | 81,850 |
| local_slots | 97.440 | 9.485 | 265,800 |

The per-pass totals across 316 selections give an additional 13.146 ms
on the first calls. Repeated queries reuse the private index. The larger
output reflects both more answered questions and per-reader evidence.
These measurements on a single logical CPU exclude parsing, serialization
time and dispatcher overhead. They do not predict end-to-end review time.
