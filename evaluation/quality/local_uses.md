# First read after a completed local write

## Measurement contract

Select exactly the destination identifier of a local assignment,
initialization or update using UTF-8 byte offsets. The question starts
after this store has completed. Reads in its own right-hand side or
read-modify-write step precede that point. On a later trip around a
loop the same source site may be a new read or overwrite. A different
binding with the same spelling cannot consume the selected value.

A structural path stops at its first direct read of this slot, another
write to it, ordinary exit or a read-free cycle. The last outcome
represents the possibility of continuing without a read. This analysis
takes nonliteral decisions independently, even at repeated tests of
the same parameter. It handles short-circuit operators, source literals
and supported conditional expressions explicitly. It makes no general
feasibility, termination, value-range or interprocedural claim.

| Status | Required structural evidence |
| --- | --- |
| `must` | At least one first read and no unread continuation |
| `may` | A first read and an unread continuation |
| `never` | Only unread continuations |
| `unknown` | Outside the supported grammar, unresolved identity, unreachable selection or exhausted budget |

All positive directions are conditional on the stated source assumptions.
The new report requires the local declaration, selected definition,
first-read identifiers and exact overwrite targets, linked to the same
slot and existing instruction and reaching-definition IDs. Lines are
one-based, ranges half-open. The first cut on a path need not be the first
identifier in source order. In a Python conditional expression the
condition precedes the chosen arm. An empty set cannot discharge the
proof. A refusal has no directional evidence.

A `never` report concerns one completed local value. The right-hand
side, statement and control path may matter independently.
[CWE-563](https://cwe.mitre.org/data/definitions/563.html) motivates
the question only. There is no removal recommendation or coverage credit.

## Source boundaries

The examples are small, hand-authored drawing functions with ordinary
initialized scalar locals and simple, synchronous control. No teaching
source is compiled, loaded or run. The scope assumes otherwise well-formed
source, ordinary built-in scalar values, full lexical information and
normal primitive evaluation. Dynamic parameters require plain integer or
Boolean inputs without user conversion or namespace hooks. A Python type
annotation alone never proves such a runtime type. JS dialects use the
shared plain ECMAScript syntax with optional primitive annotations.

Unsupported calls and operations, open names, indirect storage, captured
locals, exception handling and incomplete graphs are controls. In C, C++
and Rust arithmetic that may overflow has no general completion proof.
In C, C++ and Go, two reads of the selected slot in eager operands without
guaranteed relative order are outside this first-site profile. No pointer
target, external program or runtime effect is examined. The source budget
is 16,384 bytes, the selected unit budget is 4,096 syntax nodes, and at
most 64 first-read or terminal events can be reported. Smaller existing
graph and traversal budgets still apply.

Relevant specifications include [Java expression evaluation](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.7),
[ECMAScript logical operators](https://tc39.es/ecma262/multipage/ecmascript-language-expressions.html#sec-binary-logical-operators),
[Python Boolean and conditional expressions](https://docs.python.org/3/reference/expressions.html#boolean-operations),
[Go logic](https://go.dev/ref/spec#Logical_operators) and [evaluation order](https://go.dev/ref/spec#Order_of_evaluation),
[Rust lazy Boolean evaluation](https://doc.rust-lang.org/reference/expressions/operator-expr.html#lazy-boolean-operators),
[C11 draft N1570 §§6.5, 6.5.13–15](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf)
and the C++ working draft on [sequencing](https://eel.is/c++draft/intro.execution)
and [logical AND](https://eel.is/c++draft/expr.log.and).

## Registration

The independent renderer inserts explicit role markers for the
declaration, selected store, first reads and overwrites. The author
supplies status, exit and cycle labels. Stripping the markers yields the
source and byte positions without parser or analyzer output. A schema
check rejects an inconsistent direction. Labels are locked before
collecting old predictions or implementing the new query.

* The input digest is `1d5d701937d017c1275a123536d8bf834fe41c20d925a363703abb55bac99dfd`.
* The label digest is `766dc428b694de4da3c3d6ba66c9b08b50c478fef324e5edb6a128520df80f73`.
* The denominator is 331 distinct language/source/selection triples,
  with 106 must, 47 never, 86 may and 92 required refusals. There are
  231 distinct source texts. Dialect translations, size variants and
  selections sharing text are correlated.
* The size controls check 64 versus 65 alternative reads in Go, Python
  and Rust and oversized units in Python and C++. The extra alternatives
  illustrate the independent structural decisions, without claiming
  feasible runs for all the paths.

The baseline retains full public `syntax`, `flow`, `ir`, `reaching`,
`uses`, `use_paths` and `obligations` responses. Block liveness and
may-reaching candidates serve as context. The three read queries have
separate direction and event comparisons. An obligation's read IDs are
joined to reaching uses. A block-only overwrite gets an exact site only
if the same block and slot have a unique defining occurrence.
A guard direction from a wider or differently conditioned old query
is counted separately. It cannot be classified as a general defect.

For eligible selections `kept` and `new` compare a complete new proof
with the union of prior matching direction-plus-site sets. `lost` marks
a missing full proof where that union had matching events. `lostDirection`
also checks all previously matching directions. The new score verifies
declaration and definition positions, first-read and overwrite multisets,
slot and graph IDs against the frozen public IR and reaching evidence,
the selected definition's edge to each use, and explicit assumptions.
This last consistency check is independent of the hand labels and need
not imply the old may-reaching edges are unconditional. Repeat calls
and reverse runs must reproduce the entire case response.

## Reproduction

Use the project Python environment and fresh output destinations.

```sh
python -B -m evaluation.quality.local_uses freeze ledger.json
python -B -m evaluation.quality.local_uses old baseline.json
python -B -m evaluation.quality.local_uses old baseline-reverse.json --reverse --verify baseline.json
python -B -m evaluation.quality.local_uses typed first.json --old baseline.json
python -B -m evaluation.quality.local_uses typed reverse.json --old baseline.json --reverse --verify first.json
python -B -m unittest discover -s tests -p test_local_uses.py
```

The `public` mode uses `Inspector.at(file, start, end, facts="local_uses")`
after dispatcher integration. On the same engine it can be compared
with the typed report via `--old baseline.json --verify first.json`.
A single-CPU cost check times the first and immediate repeated direct
queries after parsing, with the unit and flow created but the IR still
lazy. One warm-up pass is followed by five alternating measured passes.
Preserve language-specific measurements, peak Python allocations, and
extra same-snapshot queries separately. Timing excludes scoring and
serialization and provides no universal latency bound.

## First run, review and costs

All ten dialects were enabled in the direct query. The first
implementation retained every previous match with complete site
evidence. It added 37 such projections. There were zero lost directions
or lost event sets and no acceptance of the 92 strict controls. Every
complete answer carried assumptions. Original and reverse raw reports
were identical within each version. The baseline matched 170 of the 239
in-domain event sets via obligations and 114 each via uses and use_paths.
Their union matched 202. The baseline guards produced 38, 7 and 19
directions respectively under those pre-existing contracts.

The table uses the union of prior direction-and-position matches.
“Scoped” is the number of in-domain positions. “Guards” lists required
refusals. The first run and final review matched all scoped positions and
all guards. CPU columns give final first and repeat direct-query medians
in microseconds, then milliseconds for 32 distinct selected writes in
one fresh unit. The last column is a separate stress measurement.

| Language | Scoped | Prior | New | Lost | Guards | First µs | Repeat µs | 32 writes ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Java | 24 | 22 | 2 | 0 | 8 | 476 | 57 | 3.59 |
| JavaScript | 25 | 25 | 0 | 0 | 9 | 376 | 56 | 3.27 |
| TypeScript | 25 | 25 | 0 | 0 | 9 | 406 | 60 | 3.27 |
| TSX | 25 | 25 | 0 | 0 | 9 | 408 | 60 | 3.26 |
| ArkTS | 25 | 25 | 0 | 0 | 9 | 407 | 60 | 3.28 |
| Go | 23 | 19 | 4 | 0 | 9 | 444 | 57 | 3.45 |
| Rust | 23 | 19 | 4 | 0 | 9 | 407 | 60 | 3.38 |
| Python | 25 | 10 | 15 | 0 | 11 | 378 | 55 | 3.13 |
| C | 22 | 16 | 6 | 0 | 9 | 392 | 58 | 3.06 |
| C++ | 22 | 16 | 6 | 0 | 10 | 387 | 57 | 3.04 |
| Total | 239 | 202 | 37 | 0 | 92 | 405 | 58 | 32.72 |

Overall direct medians were 405 µs first and 58 µs repeated. Across the
same mix an obligations query took 265 µs on first access. The latter
does less validation and produces a different evidence format. The
largest measured Python allocation peak was 613,467 bytes, including
lazy graph creation. The new profile adds no directions to the four
ECMAScript dialects on these examples. Wider pre-existing queries
remain independently available. The measured improvements concern
this specific grammar and denominator only.

After the first run, supplementary controls exposed unsupported
[overlapping Java locals](https://docs.oracle.com/javase/specs/jls/se21/html/jls-6.html#jls-6.4),
C Boolean names without a fixed dialect or macro environment, and
anonymous async header tokens. The review added scope checks and
explicit refusals. C exercises use ordinary integer tests. Accepted
dynamic inputs assume exact built-in Python int/bool or ECMAScript
Number/Boolean. The first and reviewed responses agree on all statuses,
locations and IDs. The written assumptions were made more specific.

The implementation reuses the unit's lexical bindings, ordered IR,
reaching-definition links, obligation indexes and residual path traversal.
For Python the declaration is the lexical binding's representative
assignment. No runtime ordering of separate calls is implied. Once the
whole unit is validated, its plan keeps only a write index, reachable
blocks, unit identity and remaining work allowance. It never keeps
answers or a reference to an inspector. Each selection still validates
the file, tree and anchor. After IR construction the validation walks
the unit and graph with bounded nesting. Per selection the residual walk
visits the initial suffix and at most one full pass per block, plus the
write index scan and expression work. Traversal has the inherited
8,192-step allowance, including preflight work even on reuse.

Before reuse the 320 supplementary writes took 181.01 ms in total.
The final pass took 32.72 ms. All 320 complete responses matched across
orders and before and after reuse. Independent timing of the median
first query before reuse was 369 µs, with 126 µs on immediate repetition.
These sequential measurements on a single machine include timing noise.

The SHA-256 values of the complete canonical reports are pinned below.

| Version | SHA-256 |
| --- | --- |
| Original public control | `53f2d154f7002cb337d51d2fa90133609309cd5f0f76de7c37b72097e9f5a5a5` |
| First direct implementation | `0830782ab47ece1b451199b37ea994c708d50d93f8eb5c9f0125b7f0f3e5acb5` |
| Reviewed direct implementation | `73b9376b9896243c494c20fc1996203f9e942a4974410869a560aa1b3495ba2f` |
