# Finite predicate tables

## Contract

A `PredicateContract(file, node, intervals)` is attached to one exact
whole function in the current snapshot. Use one pair of inclusive
integer endpoints per formal parameter in declaration order. The typed
API takes a tuple of two-element tuples. Public integration uses
`Inspector.assess(file, start, end, fact="predicate_table", contract={"intervals": [[lo, hi], ...]})`.
One to four axes and one to 256 points are supported. Endpoints must
be plain integers. For an explicitly Boolean formal, integer codes 0
and 1 stand for false and true, including one-point subintervals.
A numeric interval [0, 1] retains its numeric meaning on an integer
formal. Inputs are exact primitive values with no coercion from
outside the box.

A complete `predicate-table` gives `status=exact`, `inputs`, `counts`
with `true` and `false` keys, and `verdict` of `always-true`,
`always-false` or `mixed`. `trueBits` and `falseBits` are complementary
strings in ascending lexicographic coordinate order, first point on
the left and last axis varying fastest. `trueWitness` and
`falseWitness` are the first matching vectors in that order, with null
for an absent direction. Witnesses use the same integer encoding.
Each entry of `parameters` includes the zero-based index, half-open
UTF-8 declaration span and one-based line, sort and interval. All
complete answers are conditional on the explicit source and input
assumptions. No extrapolation beyond the supplied points is justified.

Missing or mismatched contracts, unresolved bindings, unsupported
syntax, overflow of a supported numeric range and exhausted budgets
produce `unknown`, reasons, empty parameter evidence and null counts,
tables and witnesses. Invalid public request shapes can be rejected
by the request validator before reaching this query.

## Language models

One isolated ordinary function must return one predicate. The
language syntax must be valid and all primitive type names must have
their standard meanings. The model assumes no external preprocessing,
generated code, overrides or transformations. A successful analysis
does not establish compilation, configuration, reachability or use by
any caller. No teaching program is executed, built or imported. No
weakness or rule label is assigned.

| Language | Parameter types | Predicate result |
| --- | --- | --- |
| Java | `int`, `boolean` | Static `boolean` method in a single class |
| C | `int`, `_Bool` | `_Bool` or `int` returning a proven 0/1 predicate |
| C++ | `int`, `bool` | `bool` |
| Rust | `i32`, `bool` | `bool` tail expression or explicit return |
| Go | `int`, `bool` | `bool` in a single-file package |
| Python | Ordinary built-in `int` or `bool` annotation, unannotated means integer | Boolean expression |
| JavaScript | Integer-valued primitive Number | Boolean expression |
| TypeScript, TSX, ArkTS | `number` restricted to integers, `boolean` | Boolean expression with ordinary primitive types |

Use the portable integer range from −32,767 through 32,767 in C and
C++. All other rows use −2,147,483,647 through 2,147,483,647. These
symmetric working ranges apply to inputs, decimal literals and every
demanded arithmetic result. Exceeding the range rejects the whole
table, including where a language could represent a larger number.
This keeps exact calculations independent of wider integer sizes,
floating-point rounding, signed wraparound and overflow settings.
The operators cannot observe the sign of numeric zero.

Allow integer addition, subtraction, multiplication and unary minus,
ordering on integers, same-sort equality, logical negation, short-circuit
conjunction and disjunction, and same-sort arms of conditionals where
available. Comparisons and logical operators in C produce truth bits.
C and C++ may test integers against zero in logical contexts. Require
Boolean logical operands elsewhere to avoid operand-valued results in
Python and JavaScript. The supported subset excludes mixed-sort
equalities, arithmetic on Booleans, casts, calls, external reads,
updates, division, fields, arrays and dynamic operations. Validate
all syntax and binding sites, including skipped operands. Only the
selected short-circuit or conditional arm contributes pointwise
arithmetic. Require statically constant arithmetic within range even
in a skipped arm.

The reference points are [JLS 21 §15](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html),
[C11 draft N1570 §§5.2.4.2.1 and 6.5](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf),
[C++ logical operators](https://eel.is/c++draft/expr.log.and),
[Rust operators](https://doc.rust-lang.org/reference/expressions/operator-expr.html),
[Go operators](https://go.dev/ref/spec#Logical_operators),
[Python comparisons and Boolean operations](https://docs.python.org/3/reference/expressions.html#comparisons),
[ECMAScript expressions](https://tc39.es/ecma262/multipage/ecmascript-language-expressions.html#sec-binary-logical-operators),
[TypeScript primitives](https://www.typescriptlang.org/docs/handbook/2/everyday-types.html)
and [ArkTS primitive types](https://developer.huawei.com/consumer/en/doc/harmonyos-guides/arkts-language-guide-types).

## Preregistration

The oracle renders separate syntax from named classroom exercises.
Handwritten point sets describe the accepted coordinates. A mixed-radix
index maps positions to vectors independently of syntax parsing and
implementation traversal. It also constructs the false complement and
both minimal witnesses. Input and label hashes cover sorted compact
ASCII JSON with a final LF. Each source, selector and contract tuple
is distinct within its language.

* Inputs `f0dad6f4690062ac1ac72ab8969ed497e4ec3ad035bde6b0166dd45d1cd618fc`
* Labels `0deee53fb6f15e23cfc7ffad6721ab9eed5a96a6a238eee7057c40db0798a103`

All 358 cases stay in the ledger. The 209 determinate tables contain
7,412 points, of which 3,715 are true. There are 131 mixed tables,
49 always true and 29 always false. The other 149 cases require
refusal. They include unsupported types, implicit conversions, free
names, calls even behind a tautological test, invalid domains, source
and depth budgets, and a demanded arithmetic step outside the range.

A successful case requires exact agreement on the table, direction,
counts, both witnesses and all parameter locations and types. Also
check the function span, reasons, completeness and presence of
assumptions. Score wrong tables, other evidence errors, unresolved
cases and guard failures separately. Compare repeated answers and
reverse order with the entire original responses. The old comparison
retains `syntax,value,guards,int_summaries` at the whole function,
`truth,declared_truth` on its selected expression and the corresponding
contracted integer summary on Java methods. Record old alignment and
availability separately. An uncontracted constant result cannot
stand in for a truth table over the requested inputs.

Use fresh output paths. The public step follows dispatcher integration.

```sh
python -B -m evaluation.quality.predicate_table freeze ledger.json
python -B -m evaluation.quality.predicate_table old old.json
python -B -m evaluation.quality.predicate_table old reverse-old.json --reverse --verify old.json
python -B -m evaluation.quality.predicate_table typed first.json
python -B -m evaluation.quality.predicate_table typed reverse.json --reverse --verify first.json
python -B -m evaluation.quality.predicate_table public public.json --verify first.json
python -B -m unittest discover -s tests -p test_predicate_table.py
```

## Implementation and first measurements

The query uses `direct_calls.parameters`, snapshot-local bindings,
primitive declaration checks and the finite correlation masks in
`guards`. A syntax pass checks both arms and confirms reads against
parameter declarations. Constants composed of literals and direct
integer arithmetic are checked before masking. The active input mask
then determines which variable arithmetic matters. Two operands with
many distinct values are joined by their common input positions to
avoid a quadratic product on repeated reads. For a fixed expression
tree the table work is linear in the number of points, subject to the
work cap. Mask size is bounded by 256 bits. The query adds no global
table cache.

Further limits include 16 KiB of source, 1,024 syntax nodes, 24
expression levels below the root and the finite evaluator's 32,768
steps. The vocabulary uses simple ASCII names, decimal integer
literals, explicit parameter types for TypeScript-family syntax and
one source file. It excludes ambiguous primitive names, additional
declarations, generic and optional parameters, and preprocessor
directives. Rejection makes no assertion about the validity of the
source in a broader language implementation.

Both old selections aligned on all 358 inputs. No prior answer
exposed a pair of truth vectors. The first candidate matched 209/209
determinate tables and refused 149/149 guards. Its 7,412 classifications,
counts, witnesses and declaration evidence agreed with registration.
Repeated and reversed responses agreed byte for byte.

A separate boundary check then identified two overclaims outside the
registered ledger. The first implementation accepted a blank Go package
name and treated a Rust prelude variant as a parameter binding.
The revision enforces the [Go package clause](https://go.dev/ref/spec#Package_clause)
and rejects ambiguous [Rust path patterns](https://doc.rust-lang.org/reference/patterns.html#identifier-patterns)
from [prelude variants](https://doc.rust-lang.org/std/prelude/index.html).
It also accepts one ordinary Go return terminator. The full registered
responses remained identical after revision. A follow-up check compared
7,412 singleton queries in reverse point order, then restored each of
the original 209 domains on the same inspector. All singleton answers
and restored tables agreed. This is a consistency check on existing
points and adds no new registered cases.

| Sorted output | SHA-256 |
| --- | --- |
| Registration | `0c4584830c9de418015cbc6a2646f6ac6c6c299fd12b91d879f4371bb383c2bf` |
| Old public queries | `efb5d3dfc4c2d8758d4324dd332cc81764cef3f9b951c8e09feb26e55c22431f` |
| First and revised typed results | `7002227aea0ec7699c873cbe5130d593cd8cb2a02eb8f72bfe4233343832ca0a` |

The revised query took a median 104.248 ms of process CPU time for
358 first calls and 67.782 ms for their immediate repeats. On the 209
determinate inputs the median individual first call took 0.325 ms.
On the 20 full 256-point boxes the corresponding median was 1.166 ms.
For context, requesting `guards` at the same whole-function selections
took 50.857 ms and 12.159 ms per batch respectively. Those requests
lack a selected branch and supply no equivalent table.

Measurements used Python 3.13.5 on one Linux CPU. Prepare one fresh
inspector, selection, flow, unit and typed contract per case outside
timing. Consecutive calls to `describe` include lazy analysis work.
Check complete equality of both answers. Alternate fact and case order,
discard a warm-up and take the median of five batch sums. Individual
medians pool the five measured passes. Times exclude parsing, public
dispatch and JSON encoding. They characterize these classroom inputs
only.
