# Position and count contracts for drawing calls

## Registered protocol

The input is a small, single-file classroom program with a marked direct
call. Treat every source as data. Never run, import or compile a sample.
Generate byte coordinates while writing the example. A parameter word
specifies positional, optional, default and final rest positions. Independent
argument plans specify direct items, repeated literal vectors, nested
expansions and holes. Flatten the plan, assign the resulting sequence by
ordinal position, collect any rest suffix and evaluate a separately given
requirement. Labels use neither parser nor engine results.

| Artifact | SHA-256 |
| --- | --- |
| Inputs | `e3da011f1c405197c9747c8e59129ba556beb5a18cbd6568a00fa336ba0a6ce4` |
| Labels | `f42c13ca5dac94558fc8190e34132c418c9599283a081a45823c1dcc7cb0e0cd` |
| Baseline engine | `1b7f630421b380c75adb90bf5479c019b67be405299dbe5751c729703144f8a9` |

The 208 contract observations cover 201 distinct file/text pairs and 112
texts. Counts across grammars and repeated contracts measure consistency
and do not represent independent random samples. The 160 known shapes
cover 230 written groups and 492 expanded arguments, including repeats.
Of these, 138 are compatible by count and 22 incompatible by count.
The other 48 observations require clean unknowns.

| Grammar | Satisfies requirement | Violates requirement | Value uncertain | Shape unknown |
| --- | ---: | ---: | ---: | ---: |
| JavaScript | 22 | 17 | 3 | 11 |
| TypeScript | 25 | 19 | 3 | 11 |
| TSX | 25 | 19 | 3 | 11 |
| ArkTS | 15 | 8 | 1 | 15 |
| Total | 87 | 63 | 10 | 48 |

## Semantics

Use [ECMAScript argument list evaluation](https://tc39.es/ecma262/multipage/ecmascript-language-expressions.html#sec-argument-lists-runtime-semantics-argumentlistevaluation)
and [binding initialization](https://tc39.es/ecma262/multipage/syntax-directed-operations.html#sec-runtime-semantics-iteratorbindinginitialization).
An absent argument and an explicit undefined can both select a default.
They differ in count and source position. Null is a supplied value.
A lexical declaration may shadow the global undefined value. Under normal
[array iteration](https://tc39.es/ecma262/multipage/indexed-collections.html#sec-array-iterator-prototype-next)
a hole supplies undefined only with no inherited indexed property. Preserve
its comma coordinate and state that assumption. A trailing separator
alone contributes nothing. A packed array contributes one argument.

Ordinary JavaScript calls permit omitted or extra arguments. For
[TypeScript defaults and optional parameters](https://www.typescriptlang.org/docs/handbook/functions.html)
and TSX, the rightmost required parameter determines the minimum positional
length. A rest array removes the upper bound. The result concerns shape.
It establishes no type compatibility, compiler acceptance or execution.
[Typed spread arguments](https://www.typescriptlang.org/docs/handbook/2/functions.html#rest-arguments)
can carry further tuple restrictions. For [ArkTS functions](https://developer.huawei.com/consumer/en/doc/doccenter-getting-started/arkts-language-guide-functions/),
admit simple annotated parameters and only [array expansion into rest positions](https://developer.huawei.com/consumer/en/doc/HarmonyOS-Guides/arkts-language-guide-advanced-operators/).
Keep uncertain dialect-specific behavior open.

The standalone query takes
`SlotContract(file, node, target, required, minimum, maximum)`. The call
node is the exact selection. The target and required non-rest parameter
names are exact declaration nodes in that file. The public request has
`target`, `required`, `minimum`, `maximum`. Use UTF-8 half-open
start/end spans for the target and each required name. Bounds are inclusive
with a nullable maximum. Each required position must receive an explicit
non-undefined value. Passing a placeholder to a default still fails this
extra requirement. A proven violation is decisive even when a different
required value is uncertain. Mark unresolved values separately.

## Evaluation

Compare the full call, declaration, default expressions, formal sites,
written groups and expanded source sites. Include all argument indices,
group indices, holes, absent positions, extras, and rest bindings. The
ordinary query must abstain from an expectation comparison. Adding the
explicit contract must leave the normal factual payload unchanged.
Unconfirmed expansion length, ambiguous target, mutation or a scope
outside the model requires a reason and no partial claim. Repeat every
query, repeat the inventory in reverse and retain all errors.

At each exact selection record the existing arity, call_binding and
argument_origins facts separately. A comparable count requires the
declared shape, count, bounds, parameter total and issue list. Report
old counts even on the open controls. Python already has a dedicated
call_binding query and Java/C have declaration-origin queries. This
protocol does not claim additional coverage in those languages.

Use new output paths for each command. The candidate runner uses the
standalone function until Inspector registers the public fact.

```sh
python -B -m evaluation.quality.argument_slots freeze --out inventory.json
# Baseline checkout
python -B -m evaluation.quality.argument_slots baseline --out baseline.json
python -B -m evaluation.quality.argument_slots baseline --reverse --out baseline-reverse.json
# Candidate checkout
python -B -m evaluation.quality.argument_slots candidate --out candidate.json
python -B -m evaluation.quality.argument_slots candidate --reverse --out reverse.json
python -B -m unittest discover -s tests -p test_argument_slots.py -v
```

## Implementation boundary

One snapshot contains one small script. Select a direct call to a unique
ordinary function declaration, either as a top-level expression or in a
standalone return or expression statement of a top-level function. The
query reuses arity's lookup and fixed-signature checks, the call_binding
module check cache and lexical declarations. Only simple constant setup
can precede the selected statement. Source positions distinguish written
items from expanded origins. Reusing a vector can repeat the same origin
in separate output slots.

The supported actuals include simple literal values, ordinary caller
inputs, lexical constants, fixed arrays, nested expansion and TypeScript
array assertions with `as const`. No mutation, implicit receiver, iterator
implementation, overload selection or dynamic spread length is inferred.
Typed signatures use primitive annotations and ordinary array rest types.
The ArkTS subset leaves the effect of explicit undefined on a default
parameter unresolved. A shadowing constant can have a known ordinary
value. A shadowing parameter parsed as a special token can defeat the
existing resolver and then the entire answer remains unknown.

Each argument has a zero-based index and writtenIndex. Its undefined
value is true, false or null for unresolved. A hole has kind hole and
the byte range of the comma that contributes it. An empty expansion
still has a group. A defaulted slot can have an argument index when an
explicit placeholder triggered the default. The separate comparison
returns sorted missing, placeholder and uncertain indices for required
slots. An incomplete source answer includes no comparison.

Budgets cover 131072 bytes and 4096 syntax nodes per script, 512 nodes
per selected call, 32 formal and 32 written positions, 64 expanded slots
or vector elements, 64 caller statements, 384 visited input expressions
and nesting depth 16. The private shape cache retains at most 32 calls
per snapshot. Requirements are compared outside that cache. The tests
check eviction, caller mutation of responses, exact declaration identity
after edits, empty and repeated spreads and 20 array hole layouts.

## Measurements

The old arity query supplied 45 matching counts, 21 in JavaScript and
24 in TypeScript. Neither call_binding nor argument_origins reported a
complete fact on these selections. The module preserved all 45 known
counts and added 115 mapped shapes. All 160 matched the independent
source sites and comparisons. All 48 open observations remained
incomplete. The initial results, a follow-up check and both final traversal
orders agreed field by field.

Supplementary syntax probes found that a parser may accept a missing
call element while omitting it from named children. Three such direct
comma forms, a restricted lexical name and an invalid numeric separator
were checked in all four grammars outside the frozen set. The initial
module gave counts on all 20, and existing arity gave counts on the ten
JavaScript and TypeScript probes. The reviewed module checks punctuation,
[restricted names and literal spelling](https://tc39.es/ecma262/multipage/ecmascript-language-lexical-grammar.html#sec-keywords-and-reserved-words)
and withheld all 20. The pre-existing query was left unchanged. An
unexpanded packed array does not require a prototype-index assumption.

| Artifact | SHA-256 |
| --- | --- |
| Baseline responses | `2808b6abb7d07923391ea94d7fd07f824c3848674d749c1bed09955c22114b00` |
| First standalone engine | `15280370a210e2af49ac82709cc224f7ecc5956f189b7f868299a2e5a44d5fc3` |
| Reviewed standalone engine | `09da64b7736200a4f0c8455b956e3ff7802bd63cdf725b7225a38618b92c30b4` |
| Candidate responses | `dca57f01b46b96b0a7b00e8a9cd42ffedd05cb13dd01a9ba6a2a3e1302ed9c54` |

Observed single-core Linux totals in milliseconds over 208 queries.
New calls include Inspector construction. The baseline requests three
existing facts at once. Standalone measurements include one slot query
and a separate contract pass. Costs describe these particular workloads.

| Run | New | Contract | Repeated |
| --- | ---: | ---: | ---: |
| Baseline | 84.149 | — | 4.609 |
| Initial module | 117.359 | 11.075 | 8.641 |
| Final module | 146.049 | 15.171 | 11.409 |
| Final reverse | 135.180 | 11.792 | 8.996 |
