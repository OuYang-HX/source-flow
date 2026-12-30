# ECMAScript Number bit operations

## Registered protocol

Classroom color and count expressions are supplied as inert text. None are
compiled, imported or executed. The independent model renders 32 binary
digits after truncation toward zero, shifts by slicing and padding, and
combines corresponding digits with truth tables. It interprets a leading
one as a negative weight for signed outputs. Mathematical reference values
use unbounded integer arithmetic under the convention below. Local examples
have separately specified input values and write-back results. Source
coordinates are measured on UTF-8 bytes. No engine results or intermediate
representations contribute to labels.

The fixed inputs, labels and edit tracks have SHA-256
`27f074d45cdc1fb974e6e33fde0ddf6338797ce77692f5f65b19f64642a83109`.
The baseline engine has SHA-256
`a51880453156d741d4373f638510ba521f94eedca3baef08a105396be43f5b53`.
There are 230 grammar-specific snapshots, 115 different source texts and
four separate four-version edit tracks. Shared templates measure portability
and do not provide independent statistical samples.

| Grammar | Preserved | Changed | Reference unavailable | Must remain unknown |
| --- | ---: | ---: | ---: | ---: |
| JavaScript | 29 | 8 | 7 | 15 |
| TypeScript | 29 | 8 | 7 | 13 |
| TSX | 29 | 8 | 7 | 13 |
| ArkTS | 25 | 0 | 0 | 32 |
| Total | 112 | 24 | 21 | 73 |

### Model and explicit requirement

The [ECMA-262 conversions](https://tc39.es/ecma262/multipage/abstract-operations.html#sec-toint32)
and [Number operators](https://tc39.es/ecma262/multipage/ecmascript-data-types-and-values.html#sec-numeric-types-number-leftShift)
specify truncation, reduction modulo 2^32, the low five shift-count bits
and the signed or unsigned interpretation of the result. The model also
distinguishes the [postfix value from its write](https://tc39.es/ecma262/multipage/ecmascript-language-expressions.html#sec-postfix-increment-operator).
ArkTS is assessed on a narrower common subset of the
[documented Number operations](https://developer.huawei.com/consumer/en/doc/harmonyos-guides/arkts-language-guide-advanced-operators/).
Require explicit number declarations, signed 32-bit inputs and intermediates,
shift counts from 0 to 31, no width-dependent left shift wrap and no
unsigned right shift of negative inputs. Other runtime or numeric models
remain open.

The explicit requirement is `{"required":"mathematical-integer"}`.
Its reference keeps integer operations unbounded through copies and
assignments. A left shift multiplies by the original power of two. A signed
right shift uses floor division, and unsigned right shift has this reference
only for nonnegative inputs. Negative or excessive distances, fractional
inputs or an excessive reference are left without a comparison value.
Distances above 127 or reference results wider than 192 magnitude bits are
outside this convention. The ordinary query gives no comparison. Under
the explicit requirement record preserved, changed or unknown for the
selected expression value. An intentional truncation implies no finding.

### Scoring and reproduction

Require the selected coordinates, actual value, stored value when selected
on an assignment or update, domain and mathematical decimal string. Each
contributing bit operation must give its location, operator, original and
converted operands, effective shift count or null and actual result. Check
source-backed literal, operator and local binding evidence. Requiring the
mathematical comparison must leave the factual payload unchanged.
Incomplete results need an explanation and no strong claims. Preserve
errors and overclaims in the denominator. The independent reference run
counts complete shifts, representation, conversions, truth and state facts
at the identical selection. Only state values are comparable to the actual
numeric result. Other facts are supplementary observations.

Repeat each query and the inventory in reverse, check all 12 incremental
transitions against cold snapshots, then reread all 16 historical versions.
Use new output files. Before public registration the runner calls the
independent describe function. After registration it uses Inspector.at
and Inspector.assess.

```sh
python -B -m evaluation.quality.number_bits freeze --out inventory.json
# Baseline checkout
python -B -m evaluation.quality.number_bits baseline --out baseline.json
python -B -m evaluation.quality.number_bits baseline --reverse --out baseline-reverse.json
# Candidate checkout
python -B -m evaluation.quality.number_bits candidate --out candidate.json
python -B -m evaluation.quality.number_bits candidate --reverse --out reverse.json
python -B -m unittest discover -s tests -p test_number_bits.py
```


## Measurement and boundaries

The unchanged baseline queried five facts at each selection. Only shifts
returned complete evidence, at 48 positions. None returned a complete state
value there. The baseline response SHA-256 including edit history is
`5981566fabb75ca4c987064bd8165ef446f89681bf8660c60b2178064ab3c0e5`.

The first independent module run matched all 157 expected values including
write-back, bit steps and evidence. All 73 open cases returned incomplete
answers. Under the explicit contract the 157 split into 112 preserved,
24 changed and 21 with an unavailable mathematical reference. Each of
JavaScript, TypeScript and TSX had 44 exact values, ArkTS had 25. The edit
tracks produced 12 exact and four incomplete answers. All 12 transitions
matched cold snapshots, and all 16 original queries remained unchanged.

Additional unscored probes found that a grammar can accept a binding
forbidden by [lexical declaration early errors](https://tc39.es/ecma262/multipage/ecmascript-language-statements-and-declarations.html#sec-let-and-const-declarations-static-semantics-early-errors).
A review added checks for missing constant initializers, [restricted
identifiers](https://tc39.es/ecma262/multipage/ecmascript-language-lexical-grammar.html#sec-keywords-and-reserved-words)
and uncertain global declarations. All seven supplementary probes moved
from a value to incomplete. Some of these bindings are legal under specific
script modes. A syntax-error probe also confirmed that the loader can refuse
a whole file before exact selection. The test checks rejection of a stale
node in that case. No registered input or scoring rule changed.

Both versions ran against the baseline plus the new module through the
standalone entry point. The first engine SHA-256 was
`ddf75f7e5ec713013e845210a94b5b30b80a7d2baeca397568ca2b470bee2f66`,
and the reviewed engine SHA-256 was
`da026d12255566add30259da07cdf308db8596743686cec6e8b0076ed748c610`.
The initial run and both forward/reverse pairs matched field by field.
Response SHA-256 including edit history was
`bff8c52cd9f2db2e6966a689d9aec04aba88818f190426c0558ecc66f7672b7c`.

Observed single-core Linux totals in milliseconds for the main 230 queries
follow. Each fresh call includes Inspector construction. The baseline
batches five existing facts. The module runs one new fact and then its
contract separately. These timings describe different workloads and
cannot establish a relative speedup.

| Run | Fresh | Contract on same snapshot | Repeat |
| --- | ---: | ---: | ---: |
| Baseline | 112.501 | — | 5.507 |
| Initial module | 79.360 | 7.476 | 7.354 |
| Reviewed module | 89.980 | 8.564 | 8.155 |
| Reviewed reverse | 89.779 | 7.970 | 7.614 |

### What one answer means

Select an exact expression by UTF-8 byte span. The standalone entry is
`describe(flow, file, node, unit, contract=...)`. Omit the contract for
an ordinary fact. Pass `NumberBitsContract(file, node)` for a comparison.
A complete answer reports one exact `value`, the applicable numeric
`domain`, a separate `storedValue` on a selected assignment or update,
and `mathValue` as a decimal string or null. The domain bounds describe the
operation's representation. The optional comparison concerns the final
expression value, including the old value of a postfix update. The trace
includes source coordinates and operand values, without identifier text
or source snippets. Query responses can be freely mutated by the caller.

Assume a valid program and normal entry into the selected straight-line
prefix. There is no TypeScript type checker, execution, or proof of global
reachability. The module handles simple lexical locals, direct reads,
copies and writes, unary signs, exact integer addition, subtraction and
multiplication, and bit operations. It follows declaration identity. A
dependent result requires at least one contributing bit operation.
Earlier unsupported effects, branches, parameter-dependent values, member
access, nested writes inside operands, mixed types, BigInt, negative
zero, rounded literals or intermediates outside the safe integer range
yield no conclusion. A fractional input can participate directly in a bit
operation only when it is an exact, bounded binary fraction. ArkTS also
requires an explicit number return type and local number annotations.

The cache belongs to one flow snapshot and holds at most 64 units and
4096 slots total, counting entries, expression records and evidence sites.
Each uncached query admits a file of at most 262144 bytes and 8192 syntax
nodes, a unit of at most 2048 nodes, 128 statements, 384 expression visits,
depth 24 and 384 evidence records. Exposed traces contain at most 96 sites
and 16 bit operations. Tests check both independent numeric answers and
the private cache limits.
