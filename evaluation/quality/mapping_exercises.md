# Closed drawing field transformations

## Scope and language basis

This classroom protocol tests preservation of integer-valued roles when
transforming one drawing record to a new record or an ordered vector.
The caller supplies the exact source-to-target correspondence. Neither
spelling similarity nor enumeration order can substitute for the policy.
A conforming answer requires every value in every row of a closed input
box. A deviation needs one concrete, jointly admissible input and the
exact expected and observed values at an output site.

The original MITRE XML in the CWE 5.1 archive dated 2026-12-16, zip SHA-256
`e04ddb2205652ad60d85116333e20b88f136229b9207b34b6b43dcff15257a56`,
identifies [1474](https://cwe.mitre.org/data/definitions/1474.html) as a class
with status Incomplete and mapping Allowed-with-Review. It concerns a
change of structure, format or representation that loses semantic equivalence.
The direct child [704](https://cwe.mitre.org/data/definitions/704.html)
concerns type conversion or casts. These exercises keep the integer type
unchanged throughout. Only the teacher's value correspondence can be judged.
No usage context, product finding, consequence or actual weakness follows.
The 0.29 finite matrix digest is checked and the four candidate cells must
be open. A later merge must independently enforce uniqueness.

* Python uses an ordinary exact dict with string keys and built-in int values.
  [Subscriptions and displays](https://docs.python.org/3/reference/expressions.html)
  select items and construct the new dictionary or list.
  [Assignment](https://docs.python.org/3/reference/simple_stmts.html#assignment-statements)
  binds a local alias. [Booleans](https://docs.python.org/3/library/stdtypes.html#boolean-type-bool)
  are excluded even though bool is an int subclass.
* Ordinary ECMAScript records have own data properties, with no proxies,
  getters, setters or changes during the conversion. The treatment of
  [property references](https://tc39.es/ecma262/multipage/ecmascript-language-expressions.html#sec-property-accessors),
  [object initializers](https://tc39.es/ecma262/multipage/ecmascript-language-expressions.html#sec-object-initializer)
  and [array initializers](https://tc39.es/ecma262/multipage/ecmascript-language-expressions.html#sec-array-initializer)
  follows ECMA-262. Limits for every dialect use the same
  [safe integer range](https://tc39.es/ecma262/multipage/numbers-and-dates.html#sec-number.max_safe_integer).
  Values are mathematical integers. Distinct signed-zero representations
  are outside the contract.
* TypeScript and TSX use a plain inline
  [object type](https://www.typescriptlang.org/docs/handbook/2/objects.html)
  with one required number property per source key. The common runtime
  is assumed after [erasure of types](https://www.typescriptlang.org/docs/handbook/2/basic-types.html#erased-types).
  No source is typechecked, compiled, imported or executed.

## Registered interface and semantics

Select the exact ordinary top-level function. Query the typed adapter
`describe(flow, file, node, unit, contract=FieldMappingContract(file, node, fields))`
in `jstring.field_mapping`. The public mode is
`Inspector.assess(file, start, end, fact="field_mapping", contract=spec)`.
The registration fixes both adapters. The typed adapter uses the snapshot's
actual file language and position and wraps only the typed answer. Public
observations are a separate stream when the new fact is integrated.

The fields tuple contains one to eight rows of
`(source, target, lower, upper)`. Public JSON contains one list `fields`,
whose objects contain `source`, `target` and `range` as the two endpoints.
All source names are distinct ASCII identifiers beginning with a letter,
at most 63 bytes. The targets are all distinct names, or a permutation of
the zero-based indices. The two schemas are closed. Each input is one
independent integer coordinate from the stated inclusive, nonempty range.
Every bound and constant has magnitude at most 9007199254740991.
An explicit scalar can therefore preserve a role throughout a singleton
domain. Two distinct source roles cannot disagree if they share the same
singleton value. Identical bounds with more than one value leave the two
coordinates independent.

One simple input and a single returned literal aggregate are allowed.
Locals may copy the input reference, copy a scalar read or bind an integer,
with a unique declaration and no mutation, shadowing or rebinding. Ordinary
JavaScript declarations use const. The input key set is a premise for Python
and JavaScript. A TypeScript declaration must support the supplied schema.
Ambiguous bindings, duplicate properties, dynamic keys, unsupported values,
calls, branch effects, optional access and uncertain scopes require refusal.
Each query is limited to an isolated source of 16384 bytes and 1200 syntax
nodes, 8 input and 8 output roles, 12 local declarations and a work cap of
8192. Budget refusals carry no partial conclusions.

The result has kind `field-mapping` at the selected UTF-8 location.
A complete answer has comparison `equivalent` or `different`, explicit
assumptions and a shape of `record` or `sequence`. It carries the exact
parameter and returned expression. Every output field in literal order
identifies its target role in contract order or a surplus, the supplying
source role or constant, the literal key and value sites, the origin
expression and each local's declaration and initializer in source order.
A field's preservation is `same-role`, `equal-values`, `different` or
`extra`. The missing list uses contract order. A witness is absent on
equivalence. A deviation has the first lexicographic input point and the
first differing target in contract order. Missing targets have priority,
followed by extra entries in literal order, then differing values. The
witness names the cause, input vector, target and literal field indices,
and expected and actual integers. A missing side is null. Incomplete
answers have `comparison="unknown"`, reasons, empty evidence lists and
no claimed shape, witness, expression or parameter. Output includes no
names or source text.

## Preregistered measurement

The generator specifies each source template separately from the intended
role and alias evidence. It enumerates every point of each paper box using
only those supplied role/constant tables. The largest box has 256 points.
It never invokes the analyzer. All four dialects transfer common scenarios.
The counts therefore describe related probes. They do not estimate field
accuracy on a population of projects.

| Set | Python | JavaScript | TypeScript | TSX | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| Preserving values | 11 | 11 | 11 | 11 | 44 |
| Changed values | 9 | 9 | 9 | 9 | 36 |
| Structural differences only | 4 | 4 | 4 | 4 | 16 |
| Explicitly unsupported | 15 | 16 | 16 | 16 | 63 |
| All requests | 39 | 40 | 40 | 40 | 159 |

The value rows cover renaming, key reordering, crossed and repeated
roles, scalar and object aliases, known constants, singleton domains,
permuted sequence contracts, an isolated role and exact size boundaries.
The same source receives different policies to exercise reuse safely.
Structural cases separately check missing, surplus, renamed and short
outputs. Controls include incomplete values, declaration conflicts, unsafe
numeric assumptions, malformed shapes, an additional alias beyond the
bound, property special cases and language-specific indirection.
Only the 80 value rows enter the two directional counts. Unknown is never
a successful comparison. The 16 structural results and the 63 required
abstentions have separate denominators. Neither can supply a direction.

A fresh single-thread ast-grep 0.51.4 observation selects all 139 distinct
original functions, using exact UTF-8 byte ranges and the finite position
adapter. Each response and each evidence site must match the registered
paper judgment. The grader distinguishes Boolean values from integer
indices and checks explicit premises. A conditional cell is available for
external review only when all directions and evidence are correct, every
anchor was recovered and each separate control behaved as specified. All
negative examples are retained and no positives are dropped. No prior
cell or existing decision is changed.

Serialize the first response before the immediate repeat, then perform a
fresh reverse traversal with an immediate repeat. All four streams must
agree. Keep all raw responses, timing samples and first failures. The
cache of inspectors is bounded at 16 per traversal. The timed query excludes
view creation and response serialization. There is no time cutoff in the
grades. The manifest hash is
`8934e9f8f0234aaa9fba8b834ac8f3856690307a5d0c4540291a0d4c02c6aea9`.

## Implementation and proof

The query uses the supplied Tree-sitter snapshot, the existing direct-call
parameter extractor, parts and position helpers, the private scalar key
decoder and the lexical bindings for the current function. These solve
different tasks from the existing named-input check on a call, Java record
equality or a direct origin trace. No names or input values are inferred
from a field's spelling. Only a selector proven against the explicit source
schema can supply a source role. The role numbers in the proof index the
caller-supplied rows, and the field numbers index the written output.

The isolated functions have either an unannotated Python parameter, a
plain JavaScript parameter or a single required TypeScript parameter with
the declared object shape. A Python return may use a dictionary display, a
list or an explicit tuple. Script code uses object or array literals with
explicit semicolons. Numeric constants are canonical signed decimal integer
literals. The supported expressions use exact identifiers for copies,
simple quoted string subscriptions and ordinary script property access.
A copied record can only be used as another record reference or as the
base of an input field read. A returned field must be scalar. Every local
initializer is checked once in lexical order, even when unused.
Other well-formed constructs can also be unsupported, including shorthand
properties, grouping wrappers, escapes, optional or readonly type fields
and prototype-related names. The grammar check is conditional on valid
source and excludes backslash escapes, raw carriage returns and unusual
line separators. It cannot prove that a future caller supplies own data
properties, primitive values, or every point of the independent box.

Each scalar origin is an input coordinate or an exact literal. Its route
retains the declarations and initializer spans used to transport the value.
At a target role, matching input coordinates are equal everywhere.
For distinct origins, try the lower endpoint vector. If values differ,
this vector is the first witness. If equal, a deviation is possible exactly
when one of the two coordinates can increase. A literal has no coordinate.
Incrementing just the later variable coordinate by one gives the first
lexicographic witness for that field. With no movable relevant coordinate
the two values agree everywhere. Select the least vector across all
differing fields, breaking ties in contract order. This proof uses the
independent, contiguous integer axes. It cannot be applied to correlated
inputs. No input product is expanded by the query.

In addition to processing the bounded function and its lexical bindings,
with L local copies, R roles and F outputs, the additional time and temporary
evidence cost is bounded by O(L² + FL + RF). The terms account for copying
bounded alias chains and witness vectors. The work units charge syntax
nodes, roles, terms, copy chains and comparisons. Work counts describe
this adapter and exclude preexisting parser and Inspector setup.

## Recorded first run

The unchanged source baseline was typewrap30, engine
`2d0fd2c077a9a58f482d9f1014778893aa1d6777e1c0bbca3e06d3f3bc66df82`.
The first and delivered module share SHA-256
`d14553bbded43a794126be09d5ef4043ab4fe15c597971c8a3b0e4e2d2b9e6e0`.
The typed measurement engine including this one addition was
`994647ea33deff1943715f27964df8f597378c8060ba21b6b62351549e557b9d`.
No change to the selection or grading was made. The four saved response
streams each hash to
`a618156dd5b4d6122388a5148e432a3dce17950269c11ffa2c91b33ef3c8f736`.
The graded report hashes to
`8ee6cdb3c3b050e7cdb3702b101fc7328b9d9b6075c8c1e10e6d73ef2e63bfdd`.

All 139 distinct source anchors were recovered exactly. The 80 comparisons
covered 2616 paper points and 252 output fields. Among these, 180 fields
used the same role, 16 preserved values despite a different source or
literal, and 56 had a witnessed difference. All 36 positive and 44 negative
directions and their evidence matched. All 16 auxiliary structural cases
matched over 432 paper points. The other 63 requests were unanswered, with
32 unsupported scalar terms, 12 uncertain bindings, 11 shape limitations,
4 duplicate output keys and 4 alias-budget stops. They count only as
abstentions. The four candidate cells retain all 44 negatives, with zero
positive misses. No matrix has been modified. Integration through the
public adapter requires its own measurement.

Seven pre-query protocol tests passed. Eight separate module tests include
all 900 two-role combinations of the small boxes and scalar functions in
the test. A complementary post-run three-role enumeration covered 46656
tables and 216000 integer points. There were 1212 equivalent tables and
45444 deviations. Verdicts, per-field equivalence and first witnesses
agreed throughout. These extra checks do not enter the original grades.

The first timed run used a single low-priority Linux core, Python 3.13.5
and ast-grep 0.51.4. Across both directions, 318 first calls on the requests
had median 199.35 microseconds and nearest-rank p95 447.48 microseconds.
The initial process call peaked at 74.32 milliseconds and was retained.
Immediate repeats had median 148.13 and p95 339.09 microseconds. The 278
separate view constructions took 27.60 milliseconds together. Original
position collection took 46.99 milliseconds. The maximum charged work was
274. These descriptive times exclude no requests. No performance claim
about existing facts or the public wrapper follows.

## Reproduction

Use the project environment, its pinned ast-grep and original 0.29
`results/finite/facts.csv`. The standalone commands use fresh output
directories for both registration and observations.

```sh
python -B -m unittest discover -s tests -p 'test_mapping_exercises.py'
python -B -m unittest discover -s tests -p 'test_field_mapping.py'
python -B -m evaluation.quality.mapping_exercises freeze fresh-registration
python -B -m evaluation.quality.mapping_exercises run fresh-typed --mode typed
python -B -m evaluation.quality.mapping_exercises verify fresh-typed
```

Once the public fact is available, collect that arm separately.

```sh
python -B -m evaluation.quality.mapping_exercises run fresh-public --mode public
python -B -m evaluation.quality.mapping_exercises verify fresh-public
```

The common group entry points are `freeze`, `manifest`, `population`,
`collect`, `observe`, `tally` and `verify`. Default observation uses the
public adapter. The prior finite driver was checked in a separate process
with only the typed adapter selected for this new group. Verification
recomputes grades from all four saved streams and original syntax hits.
Check engine and archive hashes separately for file integrity.
