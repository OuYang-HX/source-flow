# Go counter updates and exact images

## Registration

This panel contains only synthetic layout counters. The Go source is
parsed as text and never built, imported or executed. The observation is
one complete `inc_statement`, `dec_statement` or `assignment_statement` with
a simple local target, excluding a trailing semicolon. Assume ordinary
well-formed Go and the complete relevant package declarations in the
snapshot. The analysis makes no prediction about actual callers.

Use `describe(flow, file, node, unit, contract=...)`. With no contract the
formal parameters range independently over their full fixed-width types.
An optional `GoUpdateContract(file, node, inputs)` is tied to the same
snapshot and selection. Its nonempty tuple contains distinct triples of
a formal identifier node and two inclusive decimal strings. Endpoints
must be canonical, signed when negative, representable and ordered.
An omitted parameter retains its full domain. The report marks supplied
bounds as assumptions and never copies the contract into evidence.

* `before` is the target immediately before the update.
* `mathematical` is the result before reduction at the selected operation.
  For ordinary assignment, use the outermost arithmetic operation, the
  input of the outermost integer conversion, or the copied value. All
  nested operations and preceding statements take effect at their own
  types first. For example, assigning `(size + 1) - 1` at the maximal
  value measures subtraction from the *already wrapped* minimum.
* `stored` describes the actual typed value immediately after the update.
  Each of these three bounds is an exact pair of decimal extrema. A pair
  may contain holes. `storedIntervals` records exact disjoint runs.
* `preservation` compares the mathematical and stored results for every
  admitted input, yielding `all`, `some` or `none`. An unmodeled query
  has null results, empty intervals and evidence, and a reason.
* The target and declaration name each have a file, a one-based line and
  a half-open UTF-8 byte interval. A type name is reported as its fixed
  primitive, with `byte` and `rune` normalized. Defined type identity must
  still be checked during arithmetic and assignment.

The [Go specification on increment and decrement](https://go.dev/ref/spec#IncDec_statements)
and [assignment](https://go.dev/ref/spec#Assignment_statements) gives the
corresponding binary operation with single evaluation of the target.
[Integer operations](https://go.dev/ref/spec#Integer_operators),
[overflow](https://go.dev/ref/spec#Integer_overflow) and
[numeric conversions](https://go.dev/ref/spec#Conversions_between_numeric_types)
determine the stored result. In particular, division truncates toward
zero, and dividing the signed minimum by negative one yields the minimum.
[Constant representability](https://go.dev/ref/spec#Representability)
and [assignability](https://go.dev/ref/spec#Assignability) apply before
any run-time arithmetic. The classroom model rejects an out-of-range
typed constant. [Scope](https://go.dev/ref/spec#Declarations_and_scope)
and [type declarations](https://go.dev/ref/spec#Type_declarations) govern
shadowing, aliases and distinct defined types.

## Independent oracle and comparison

The 279 requests have 225 exact labels (81 all, 65 some, 79 none) and
54 mandatory abstentions. Of the modeled requests 63 specify input bounds.
Variants of one formula are correlated. Sizes include every fixed signed
and unsigned width, values beyond exact binary64 integer precision, the
two predeclared aliases and package or local type declarations. Other
cases cover explicit conversion, shadowing, nested arithmetic, zero
initialization and preceding writes. Controls include stale or invalid
contracts, machine-sized types, unresolved operations, declarations of
different types, pointer or closure effects, partial selections, uncertain
package identity and budgets.

The generator supplies the declarations, update spelling, expected
mathematics and source markers independently of the engine and parser.
Small input boxes are enumerated by independent integer formulas. The
oracle extracts low bits with a mask and interprets the sign bit. For
complete, non-enumerated intervals, translation by one is a bijection
on residues. Independent full-width sums and differences attain every
integer between their mathematical extrema and cover every residue.
Converting a full wider domain to a smaller width also covers every
residue. The mixed classifications follow from an in-range witness and
an out-of-range endpoint in each of these cases.

For the prior capabilities, select the identifier immediately returned
after the assignment. Compare finite `state` answers to the exact stored
runs and `constraints` bounds to the extrema. For an explicit outer cast
also compare `conversions` on that cast. Report these as projections only.
No prior fact supplies the full update contract. Exclude controls and
explicitly conditioned inputs from those comparisons, leaving 162 queries.

The candidate must match the entire output shape, both location anchors,
operator, fixed type, every range, preservation and assumption presence.
Evidence must be bounded, source-backed and contain both anchors.
Require a cleared unknown and reasons on every control. Retain exceptions,
missing, unstable and wrong answers. Reuse a view for identical sources
with different contracts. Record each answer twice, then reverse request
order in a fresh process and compare canonical ledgers by identifier.
Timing totals include first and repeated queries separately. Wall time also
includes snapshot creation, encoding and scheduling. The reference and
candidate perform different work.

| Frozen artifact | SHA-256 |
| --- | --- |
| Inputs | `d53573cb3d41a782357f2e9aa813af3e8b603c43aba3cafe9786fe3f82c9d58a` |
| Labels | `5caa1afe98c6b6f1b11c03d080993ee2fc73c071f48b62dcedce167294fa11e5` |
| Generator and scorer | `c7fa311898da1ab269d116dc4ae208ffae23b568d136905bdf83179fd6326d4e` |

Use separate new directories for each run, appending `--baseline` or
`--reverse` to the observe step when needed. To test an earlier source
snapshot, use the same registered script with that snapshot.

```sh
python -B -m evaluation.quality.go_updates freeze "$D"
sha256sum "$D"/inputs.json "$D"/labels.json evaluation/quality/go_updates.py
python -B -m evaluation.quality.go_updates observe "$D"
sha256sum "$D"/responses.json
python -B -m evaluation.quality.go_updates score "$D"
python -B -m unittest tests.test_go_updates
```

## Supported transfer and limits

The selected function must be a nongeneric top-level function in an
explicit Go package. Its body may contain straight-line declarations,
blocks, updates and a final return. The query validates the whole body
and snapshots the selected write before any later statements. Simple
parenthesized targets are permitted. Assignment and arithmetic require
identical declared type identities or representable untyped constants.
A nonconstant conversion explicitly written in the source may narrow.
The operation reported in `operationKind` is one of `+`, `-`, `*`, `/`, `%`,
`copy` and `conversion`. The separate `operator` field records the source
token such as `++` or `=`. Go update statements have no expression value.

The existing Go declaration index resolves alias chains, parameter and
block bindings, and package constants. The query reuses the existing
fixed-width integer descriptors and interval conversion. A declaration
without an initializer starts at the type's zero. A short declaration
without an explicit integer type needs a typed right-hand value. Local
and package constant expressions use the existing bounded Go constant
evaluator. This allows constant shifts within those declarations, while
the update itself does not model shifts.

For up to 256 input combinations, every parameter and expression uses
one shared tuple order. Operations combine corresponding entries, and
singleton columns may be compressed. Grouping the distinct outputs into
adjacent runs retains gaps. For larger domains the analysis tracks exact
interval unions and the set of input declarations on which each depends.
Addition and subtraction of two such unions are exact when their
dependencies are disjoint. Translation across a width boundary splits
the image into disjoint runs or covers the entire width. No correlated
large-domain arithmetic or nontrivial multiplication of wide intervals
is claimed. A divisor that could be zero invalidates the entire result.

The bound is 64 source files, 32,768 bytes in the selected package,
4,096 syntax nodes per relevant root, four named parameters, 64 body
statements, 12 block/list levels, 20 expression levels, 128 shared
expression and declaration steps and 8,192 arithmetic row or interval
pairs. The declaration index and evidence have independent limits.
Wide operations use at most eight runs per image. Finite rows can yield
up to 256 runs. At most 64 source positions are recorded. The input
grid, updates and evidence are local to one request. Only the existing
snapshot's bounded declaration tables can be shared.

Unsupported control, address taking, indirect writes, unclassified
calls, imported packages, ambiguous names, machine-sized types and
budget exhaustion clear the result. The source set must already contain
the intended package files. Explicit [build constraints](https://pkg.go.dev/cmd/go#hdr-Build_constraints)
are rejected. There is no inference of file selection by platform,
compiler options or a build system. The query does not check general
program validity. To withhold numbers from a review, remove `before`,
`mathematical`, `stored` and `storedIntervals`.

## Recorded results

The reference on the 0.21.0 snapshot returned no finite `state` image
or exact `constraints` bounds on the 162 comparable post-update reads.
All 11 comparable standalone `conversions` answers were exact. The
remaining 117 requests were excluded from that prior-fact comparison.
The first candidate returned all 225 exact observations, including all
81 fully preserving, 65 partly preserving and 79 fully changing cases.
The 54 controls all returned cleared unknowns.

After recording that run, additional syntax probes found that the
first version used a supplied declaration even under a build tag and
abstained on valid parenthesized targets and local constant shifts.
The revised version rejects build constraints and recognizes those two
syntax forms. Its outer operation field is named `operationKind` to
distinguish it from the operation range used by other languages.
All original labels and scores stayed fixed. Eight small tests also
checked updated package snapshots, alias identity, conditional query
isolation, discontinuous images and protection of unknowns.

The following times were recorded serially on one Linux CPU with
Python 3.13.18. Every run used 242 distinct synthetic source snapshots.
The reference omits conditioned lookups. Its timing is unsuitable for
calculating a relative speedup. Within each version, canonical response
files from forward and reverse order were byte-identical.

| Run | First queries (ms) | Repeat queries (ms) | Wall (ms) |
| --- | ---: | ---: | ---: |
| Reference | 101.925 | 5.222 | 130.407 |
| Reference reverse | 157.699 | 5.789 | 202.831 |
| First | 86.727 | 25.300 | 143.235 |
| First reverse | 90.658 | 25.185 | 148.729 |
| Revised | 93.753 | 26.900 | 154.621 |
| Revised reverse | 95.844 | 26.193 | 155.036 |

After one warm-up, separate 31-query medians were 0.152 ms for a full
`int8` parameter multiplied by itself and 0.047 ms for independent
full-width `uint64` parameters added together. In this standalone
measurement, importing `jstring` did not load the optional module.

| Recorded artifact | SHA-256 |
| --- | --- |
| Reference engine | `a51880453156d741d4373f638510ba521f94eedca3baef08a105396be43f5b53` |
| Reference responses | `a86d2f9f17b174fd4193d2b5966f2e53fdb3fd042c355daa56c1d16fbda4d5a7` |
| First module | `c1dbbb242ecb691dd042c4616a3d7fc32fedfc4787d7a617f0869f5f6b2e0f03` |
| First responses | `74def1ca6a7103ef0778ce663cc2710db3101cdc3c5473e4eff77e9e4b6fc160` |
| Revised module | `ce73ea4c0f57dd7a258be6a4e00f61c22f81b3a339e618247612cfff2f1ccef6` |
| Revised engine | `6df039febfad5309a93278f3d3244456324e3ba4fdf487748cbf3f98d322f861` |
| Revised responses | `8b74d17c9cc1c4282c632fd220d49c17b4257c5c26c7cdb578498379d8f51f4c` |
| Both candidate scores | `468f06a31605177f5eead71691dee65a754b1e7854da90f85c31839fc716554e` |

The response ledger carries an engine fingerprint. Integration into
another release can change its digest even for identical response rows.
