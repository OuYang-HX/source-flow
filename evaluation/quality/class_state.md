# Java class field accesses

## Question and scope

Which fields are declared on a small Java drawing class, and which direct
accesses in its methods name those declarations? The query reports
`static`, `final`, and `volatile` separately. A source-level read or write
can be in a branch that never executes. No claims concern initialization
order, call effects, scheduling, synchronization, atomicity, or defects.
[CWE-1058](https://cwe.mitre.org/data/definitions/1058.html) requires
additional context concerning threads. This exercise gets no coverage
credit for that entry.

The rules follow the Java SE 21 specification on [scope, shadowing and
obscuring](https://docs.oracle.com/javase/specs/jls/se21/html/jls-6.html#jls-6.3),
[field declarations](https://docs.oracle.com/javase/specs/jls/se21/html/jls-8.html#jls-8.3),
[field access](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.11),
[updates](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.14.2)
and [assignment](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.26).
An initializer has its own location. A simple field assignment writes at
the target identifier. An update or compound assignment both reads and
writes at that identifier. Separate occurrences remain separate even on
the same line. The lists follow source order, without implying execution
order. A parameter or block local can shadow a field for simple names.
The same class name as qualifier is accepted only when unambiguous.
A direct `this` requires an instance context.

## Contract

Select a top-level class, a direct member method, or its declaration name
at an exact UTF-8 byte range in one complete supplied Java file. The
selected method view includes every field and only the selected method's
accesses. Other method bodies need no access analysis for that view. The
class view requires all direct methods. Lines are one-based and byte
ranges are half-open. The output contains locations, fixed labels and
counts. It omits the source text and identifier spellings.

* `fields` follows declaration order. An item includes the declaration
  name, optional initializer, primitive type, flags and read/write counts.
* Each `methods` row includes its name location, static flag, and
  `accesses` with a zero-based field index, access mode and receiver
  (`simple`, `type` or `this`). An independent `shadowed` list links
  parameter or local declarations to homonymous fields and lists local
  uses excluding the declaration itself.
* `complete` and `status=exact` require all evidence for the selected
  scope, under the stated ordinary Java source assumptions. Unsupported
  input yields `unknown`, an explanation and empty lists. Empty lists on
  a complete answer can describe a class without fields or methods.

The declared subset has a standalone class, unambiguous direct methods,
`int` and `boolean` storage, optional simple literal field initializers
and ordinary expressions in blocks, conditionals and returns. The query
assumes otherwise well-formed Java and performs no compiler validation.
Imports, inheritance clauses, extra types, constructors, initializers as
blocks, blank final fields, unknown receivers, arrays, unresolved names,
calls in the selected bodies and ambiguous bindings are outside the
registered subset. The budgets are 16,384 source bytes, 4,096 syntax nodes,
24 fields, 16 methods, and 96 reported accesses across the chosen scope.
The exercise never executes, compiles or loads a Java example.

## Independent registration

The generator labels names, literal initializers, declaration flags,
receivers, local shadowing and access modes by hand. Stripping the markers
produces inert drawing examples and counts bytes independently of the
parser. Counters and method subsets are projections of these annotations.
The 58 sources provide 96 distinct source/range pairs, comprising 20
complete classes, 22 complete method projections and 54 required refusals.
The projections reuse sources and are correlated. They contain 80 field
rows, 57 method rows and 18 shadow declarations. Boundary queries at 96
updates contribute most of the read-write operations. The `ordinaryEdge*`
counters also exclude all three groups of positive scale cases.

* The canonical input SHA-256 is
  `965c098dbba2fdc80701c54e45bbd89fb7e4f63bc1c941486b1d51f354cabbf3`.
* The independent label SHA-256 is
  `17503a90fbb3f2a39b0fbedf3ff430b2c9238489e455993826e1e0a0d518263a`.

The primary score requires the complete projected rows, flags, shadow
evidence, scope, selection and status. Complete answers must include
assumptions and refusals must include reasons. A secondary comparison
counts the multiset of (method offset, field index, access offset, read
or write) edges. Missing edges count against recall. Field-level confusion
counts for reads and writes separately ask whether a non-final static
declaration has the corresponding access in scope. Absent rows count as
unknown there. Refused positive queries and accepted guards are separate.

The legacy control stores the original public `syntax`, `symbols` and
`scoped_symbols` responses at the selection, plus both symbol queries at
every annotated field and shadowed-local reference. Its local binding
counts describe the existing capability. No missing field mapping is
treated as an old prediction of zero accesses.

During the pre-implementation legacy run two controls failed alignment.
The inspector rejected malformed syntax and a Java Unicode escape before
returning a syntax node. Both original results are retained. Before
running the candidate we added a separate front-end refusal bucket.
Only an expected unknown can satisfy it, with the exact source error,
no selection and no inferred fields. The direct runner records the same
error envelope when no typed query can be made. All 96 source ranges,
labels and the comparison of every available selection stay fixed.

## Reproduction

Use the project Python environment and fresh destinations. Each replay
queries every range twice. Consecutive selections on the same source
share a snapshot. Reverse runs compare all responses by case identifier.

```sh
python -B -m evaluation.quality.class_state freeze ledger.json
python -B -m evaluation.quality.class_state old old.json
python -B -m evaluation.quality.class_state old old-reverse.json --reverse --verify old.json
python -B -m evaluation.quality.class_state typed first.json
python -B -m evaluation.quality.class_state typed reverse.json --reverse --verify first.json
python -B -m unittest discover -s tests -p test_class_state.py
```

After dispatcher integration the `public` mode uses
`Inspector.at(file, start, end, facts="class_state")`. It can be checked
with `--verify first.json` on the same engine. The cost check uses one
CPU, six alternating forward and reverse passes over fresh snapshots,
and separate timing for first and repeated direct queries. Parsing,
inspector setup, output serialization and scoring are outside the measured
interval. A separate pass measures Python allocations with tracemalloc.

## First run and limitations

On the frozen baseline the original queries returned 94 aligned selections
and two front-end refusals. Both symbol queries resolved all 20 local
references and none of the 261 field occurrences as locals. They exposed
no joint field/method table. All original public responses remained
byte-equivalent after the front-end bucket was added.

The first direct implementation produced 20 exact class and 22 exact
method projections, 52 semantic refusals and two front-end refusals.
All 80 field rows, including counts, matched. The 465 expected read or
write edges matched with zero missing or extra edges. Excluding the
positive scale groups leaves 81 matched edges, again with zero missing
or extra. Non-final static field reads had 19 true positives and 61 true
negatives. Writes had 20 and 60 respectively. Forward and reverse
responses were identical. The SHA-256 of the complete canonical first
report is `ad9103f4ce411a3778ac05e2ccdf24b673a035e74c9dda80f23ed778e18d9389`.

One Linux CPU, a warm-up pass and five measured passes gave median CPU
times of 21.35 ms on the first direct queries and 19.80 ms on immediate
repeats across 94 selectable positions. Individual medians were 143 and
133 microseconds. The separate allocation pass saw a median peak of
9,774 bytes and a maximum of 192,463 bytes per query. These figures
exclude the public inspector's result cache. They describe this small
corpus and machine. The new module keeps no cache. Syntax traversal is
bounded to 64 levels. Local resolution uses the existing Java scoped
index, with worst-case lookup proportional to lexical depth per name.

A separate post-run development check crossed field and method static
flags, field finality, three local contexts, three receiver forms and five
read, write or update forms. Its 170 accepted projections and 190
refusals matched the small hand-derived matrix. These extra checks are
outside the frozen denominator. The results estimate neither real-world
accuracy nor thread behavior.
