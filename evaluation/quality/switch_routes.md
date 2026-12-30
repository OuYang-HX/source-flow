# Direct routes between switch clauses

## Scope and language conventions

Select a complete ordinary switch statement in one function. Java
uses the parser's `switch_expression` node in statement position. An
expression that yields a value is outside this profile. JavaScript,
TypeScript, TSX and ArkTS use their common ECMAScript statement syntax.
Go uses expression switches. C and C++ require a compound body with
direct labels. No source example is compiled, loaded or run.

A group is one written header and its body, in source order. Its
`labels` list records the full header from the `case` or `default` keyword
through the last value, excluding the delimiter. A comma-separated
list is one header. Repeated colon headers retain separate source rows
so that a row with no statements is visible. This presentation splits
stacked labels which the Java grammar can describe as one statement
group. A comment alone leaves an empty group. An explicit empty statement
or block is a body. Positions use one-based lines and half-open UTF-8
byte offsets.

`fallsThrough` asks if, **starting at the selected group's body**, a
direct structural path can reach the next header without leaving the
group first. It excludes a dispatch from a later loop iteration, a
no-match test and an exit followed by a new entry into the switch.
Branches are structural alternatives. This makes no feasibility or
selector-value claim. The final group has no successor and reports
false. A nonterminal empty group has no body to measure and reports
null. All empty groups are excluded from directional counts.

* [Java SE 21 §14.11](https://docs.oracle.com/javase/specs/jls/se21/html/jls-14.html#jls-14.11)
  distinguishes colon statement groups and arrow rules. A rule cannot
  fall through to its neighbor. A combined null/default header counts
  as a written default even when its routes are outside the profile.
* [ECMAScript CaseBlockEvaluation](https://tc39.es/ecma262/multipage/ecmascript-language-statements-and-declarations.html#sec-runtime-semantics-caseblockevaluation)
  distinguishes dispatch from continuing through subsequent statements.
  A middle default retains its source position. The typed projections
  concern common syntax only.
* [Go expression switches](https://go.dev/ref/spec#Expression_switches)
  require an explicit [fallthrough statement](https://go.dev/ref/spec#Fallthrough_statements)
  for a direct transfer. An ordinary end of a clause leaves the switch.
* [C11 draft N1570 §§6.8.1 and 6.8.4.2](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf)
  and the [C++ working draft](https://eel.is/c++draft/stmt.switch)
  allow control across labels. Indirect labels inside an unrelated
  nested statement are outside this direct-body contract. A nested
  switch has its own labels.

## Completeness and safeguards

Only a complete `switch-routes` report authorizes use of the ordered
`groups` array. Its `entry` values are public extended graph header
block IDs. Positive `blockPath` witnesses start there and terminate at
the very next header. Other rows carry an empty path. Only
`defaultComplete=true` authorizes a Boolean `hasDefault`. That separate
fact reports a written default in the selected switch, including when
control has no result. The absence of that label says nothing about
exhaustiveness, correctness or intent.

The ordinary profile assumes valid syntax and normal evaluation of
the supported classroom scalar statements. It makes no data-flow,
implicit-exception or call-target inference. Named transfers, unsupported
calls, handler cleanup, patterns, Go type switches, ordered dynamic
dispatch and uncertain label ownership are separate controls. A source
is limited to 16,384 bytes. Header inspection accepts at most 128 groups,
route analysis at most 64, subject also to the existing graph bounds.
Unsupported control produces reasons and an empty group array. Duplicate
or ambiguous default ownership cannot establish absence.

## Independent registration

Author-supplied label titles, bodies and direction tags are rendered
into small drawing and counting examples. Byte ranges are measured while
appending the headers, independently of any grammar implementation.
The frozen register contains 216 language/source/selection triples
from 166 distinct texts, including translated and closely related cases.
Of these, 167 require complete routes, 32 require only a default fact,
and 17 require neither. There are 537 expected group rows, with 31
empty, 94 positive and 412 negative nonempty rows. The main count
includes terminal cases and size checks. A secondary comparison also
excludes terminal groups and the explicit scale series.

* The canonical query SHA-256 is
  `8b473fc2fa918d760875776e935e6f047266e708057c79dfac31c258e0d3ef03`.
* The canonical label SHA-256 is
  `b3ab076aaf0df63b92b829bdbfc3e4c681821a88d48d3f577f1d319d4ea216fc`.

The control run stores original public `syntax`, `control` and
`dominance` responses. Its narrow comparison checks only for a graph
edge literally tagged `fallthrough` entering the next aligned dispatch
target. This deliberately simple projection can miss conditional,
loop and nested exits. It measures the information in that tag alone.
It does not attribute a negative prediction to the prior analyzer.

The candidate comparison checks completeness, independent default status,
all labels and exact positions, emptiness, direction, evidence alignment
and each witness edge against the original graph. A witness cannot leave
the source interval between the two headers. A refusal on a required
route counts separately. A complete route on a protected input counts
as false acceptance. Each run repeats every query on the same snapshot.
A reversed run compares the full canonical case map.

## Reproduction

Run with the project Python environment and unused output paths.

```sh
python -B -m evaluation.quality.switch_routes freeze ledger.json
python -B -m evaluation.quality.switch_routes old baseline.json
python -B -m evaluation.quality.switch_routes old back.json --reverse --verify baseline.json
python -B -m evaluation.quality.switch_routes typed forward.json --old baseline.json
python -B -m evaluation.quality.switch_routes typed reverse.json --reverse --old baseline.json --verify forward.json
python -B -m unittest discover -s tests -p test_switch_routes.py
```

After dispatcher integration `public` uses
`Inspector.at(file, start, end, facts="switch_routes")`. Compare it
through `--old baseline.json --verify forward.json` on the same graph
version. The cost check measures direct first and repeated CPU time,
including the lazy extended graph on the first call, after creating the
parser snapshot, function unit and flow. Use one warm-up pass followed
by five alternating measured passes on one CPU. A separate tracemalloc
pass measures peak Python allocations. Neither timing nor allocation
counts include scoring or JSON serialization.

## First run, review and cost

All 216 source selections aligned. Ordinary control alone yielded no
complete switch graph. Extended control completed 199 selections and
aligned dispatch for all 167 registered complete route cases. Only 59
of the 94 direct paths had a corresponding explicit fallthrough tag.
The tag-only control missed 35 positive paths and had six additional
edges from tails which the group's entry could not reach.

The first direct pass matched all 167 full reports, 32 default-only
reports and 17 protected selections. Its summary inadvertently combined
two counters under `defaultExact`, adding 216 default-status matches
and 32 default-only cases. The original report is retained. Renaming
the first counter to `defaultFactExact` separated the totals. The
inputs, labels, individual scores, raw responses and case digest were
byte-identical across this reporting correction.

Supplemental checks then excluded preprocessing elsewhere in a native
unit, potentially nontrivial C++ declarations, [compile-time C++ branches](https://eel.is/c++draft/stmt.if)
and simple repeated case spellings outside ECMAScript. The repeated-name
guard does not establish equivalence between differently written
constants. The review refined the refusal wording for two indirect
native label controls. All registered source locations, routes,
default facts and scores remained unchanged. Forward and reverse
reports matched byte for byte within each version.

| Language | Complete | Default only | Neither | Positive | Negative |
| --- | ---: | ---: | ---: | ---: | ---: |
| Java | 23 | 6 | 4 | 14 | 92 |
| JavaScript | 20 | 4 | 2 | 13 | 25 |
| TypeScript | 20 | 4 | 1 | 13 | 25 |
| TSX | 20 | 4 | 1 | 13 | 25 |
| ArkTS | 20 | 4 | 1 | 13 | 25 |
| Go | 25 | 5 | 3 | 4 | 106 |
| C | 19 | 2 | 2 | 12 | 25 |
| C++ | 20 | 3 | 3 | 12 | 89 |
| Total | 167 | 32 | 17 | 94 | 412 |

The last two columns count nonempty groups. There were no missed
or additional routes. Omitting scale cases and final groups leaves
94 positive and 70 negative controls. These small correlated inputs
give no estimate of general program accuracy.

A single Linux CPU gave a median of 169 µs on the first direct query
and 63 µs on immediate repeat. The median batch times were 39.22 and
16.56 ms for all 216 positions. Median and maximum per-query peak
Python allocations were 15,136 and 455,037 bytes. The query reuses the
existing expanded graph. Within it the walks of adjacent groups are
disjoint except for endpoints. Each group stops before leaving its
source span, and a visited set bounds cycles. No new result cache is
created. Native preprocessing checks are bounded to 8,192 source nodes
and the selected function to 4,096 nodes. A single case list can have
at most 32 recorded values in a complete route report.

| Canonical report | SHA-256 |
| --- | --- |
| Original graph control | `caad347e4acda33d661ecdae2b8db10bd5124bacaf9cf6fa366055f5c0976631` |
| First run including combined summary counter | `8086ac1efc5cf5d7f1d0c86f814f683f94e0f9184f58a4fbb097a61a31df84c0` |
| Reviewed result | `2e9855e5030398cb437f7b6e9968baa2611449d98c857bf936a05a9e170d2022` |
