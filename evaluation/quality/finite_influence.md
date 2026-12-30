# Parameter influence on finite Java integer results

## Registered question and contract

For a selected method and a closed integer box, can changing one argument
alone change the returned integer? This is a conditional statement about
ordinary calls to the isolated methods in a snapshot. It says nothing about
which inputs occur in practice, whether a caller evaluates a particular
argument, or whether a parameter should be removed.

Select the complete Java `method_declaration`. Use the existing
`IntSummaryContract(file, node, intervals)` and
`describe(flow, file, node, unit, contract=...)`. Intervals are a tuple of
pairs in declaration order. The public integration uses
`Inspector.assess(file, start, end, fact="finite_influence", contract={"intervals": [[-2, 2], [1, 1]]})`
for a two-parameter example. A plain fact request has no domain and stays
unknown. Contracts bind to the selected syntax node in this snapshot.
Invalid JSON shapes can be rejected before analysis. A reversed interval
or a wrong number of intervals cannot certify a result.

Reuse the [integer summary language and limits](int_summaries.md). This
includes up to four Java `int` arguments, 128 points total, a single ordinary
class, static helpers, simple locals, comparisons and returns. Intermediate
integer operations use Java values, including signed wrap and explicit
narrowing. See Java SE 21 [JLS §4.2.2](https://docs.oracle.com/javase/specs/jls/se21/html/jls-4.html#jls-4.2.2),
[§5.1.3](https://docs.oracle.com/javase/specs/jls/se21/html/jls-5.html#jls-5.1.3)
and [§15.18.2](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.18.2).
No building, importing or running any Java input. These examples assume
well-formed ordinary methods apart from explicit rejection tests.

## Evidence and decision

A complete answer has kind `finite-influence`, status `exact`, the selected
location, assumptions, input count and one row per declared parameter.
Each row gives its zero-based index, declaration position, closed interval,
status, monotonicity, adjacent counts and the first increase and decrease
witnesses, or null when absent. Locations use one-based lines and half-open
UTF-8 byte offsets. A witness contains two full input vectors and the
corresponding Java return values. Order witnesses by smallest positive
step and then by lexicographically smallest starting vector.

* `fixed` means only one value in this coordinate. There is no distinct pair.
* `invariant` means at least one comparable pair exists and every pair
  holding the other arguments fixed returns equal values.
* `changes` means at least one such pair returns different values.
* `unknown` applies to the entire query on an unconfirmed contract, operation
  or budget. It carries reasons, no input count and no partial rows.

The empty parameter tuple has one input and no rows. For a coordinate of
width W in an N-point product, there are N/W slices and N − N/W adjacent
pairs. Completeness requires the **full Cartesian product of contiguous
closed integer intervals**. For any two comparable points in a slice, the
successive differences telescope to their return difference in mathematical
integers. A positive total therefore has a positive unit step, and likewise
for a negative total. Equality on every step implies equality throughout
every slice. The adjacent criterion and minimality argument do not extend
to sampled rows or arbitrary sparse or correlated input sets.

Count steps by increasing, decreasing and equal returns. Monotonicity is
strict when all steps have one strict sign. Equality with one strict sign
gives `nondecreasing` or `nonincreasing`. Two strict signs give
`nonmonotone`, including opposite signs in different slices. The direction
must work uniformly for all choices of the other arguments. All equal steps
give `constant` in this coordinate. No steps give `fixed`. Comparisons order
the returned signed values directly, with no Java subtraction to compare them.

## Frozen independent scoring

The registration generator is standard-library-only. Each classroom formula
has a separate mathematical specification. Boundary returns are tabulated
by hand. The reference examines all distances among points differing only
at one coordinate. It classifies from that full set, independently selects
the shortest witnesses and separately counts adjacent comparisons.

* 64 unique source and contract combinations on 52 distinct texts. Changing
  the domain of the same method is intentional. Input SHA-256
  `6031826f9d8e757275cbeb8edb290f45837152c38f04b2fe8a4d2fbdb1a47f62`.
* 46 exact queries covering 1,023 points, 82 parameters and 1,816 adjacent
  comparisons. Expect 52 changed, 24 invariant and 6 fixed parameters.
  Label SHA-256
  `bbe44bd862a035ce100aed8109496219624f7bf85acc4ca85dcd6f77fcaa87f7`.
* 18 guards cover domain, unsupported syntax, call resolution, recursion
  and resource limits. These require reasoned refusal. They are excluded
  from the 82 parameter classifications.
* Exact scores require the selected range, count, assumptions, every
  parameter declaration, status, trend, step count and both minimal
  witnesses. Unknown, other mismatches and guard failures are separate.
  Recheck with the query order reversed, including singleton requests.

Three old projections are recorded. First use only the public whole-domain
`int_summaries` set to prove fixed axes, constant returns or the sole varying
axis of a nonconstant result. Second, combine it with complete `parameters`
value and condition roles and unique `return_origins` on every returned
expression. An axis absent from all roles cannot contribute here. A
common direct formal origin gives a projection onto that argument. With
one remaining undetermined axis and nonconstant output, that axis must
matter. These are sufficient rules, with no claim that the projection
extracts all possible information. `dependencies` describes the file graph.
A syntactic role is recorded separately and does not assert influence.

Finally, after a successful full-domain query, ask the existing public
summary at every singleton in the domain, retaining each complete response.
Reconstruct the ordered table and score it with the all-distance reference.
An unsupported or over-budget domain is never subdivided. This stronger
baseline measures the cost of extracting the same information with the old
interface. The proposed fact should reduce requests and expose direct
evidence without increasing the input or expression budget.

From the repository root, use fresh output paths for each invocation.

```sh
python -B -m evaluation.quality.finite_influence freeze ledger.json
python -B -m evaluation.quality.finite_influence old old.json
python -B -m evaluation.quality.finite_influence old old-reverse.json --reverse --verify old.json
python -B -m evaluation.quality.finite_influence typed first.json
python -B -m evaluation.quality.finite_influence typed reverse.json --reverse --verify first.json
python -B -m evaluation.quality.finite_influence public public.json --verify first.json
python -B -m unittest discover -s tests -p test_finite_influence.py
```

## First results

On the frozen baseline and the first typed adapter, all 46 exact queries
and all 18 refusals matched the registration. Full outputs matched byte for
byte in both traversal orders. The additional unit checks include all 729
maps from a six-point rectangle to three ordered values, a changed helper
in an updated snapshot and observation limits even on cached helper calls.

| Projection | Changes / 52 | Invariant / 24 | Fixed / 6 | Unknown / 82 | Wrong |
| --- | ---: | ---: | ---: | ---: | ---: |
| Whole-domain value set | 15 | 7 | 6 | 54 | 0 |
| Add structural roles and common formal origins | 19 | 11 | 6 | 46 | 0 |
| Old summary plus singleton requests | 52 | 24 | 6 | 0 | 0 |
| First typed influence query | 52 | 24 | 6 | 0 | 0 |

Among the 24 invariant parameters, 19 have a value or condition role in a
complete structural answer. Algebraic cancellation, equal outcomes and
domain restrictions explain how a real syntactic dependency can coexist
with unchanged results. Across all 64 queries the role query was complete
53 times, the file graph 63 times, and 34 of 78 selected return expressions
had unique structural origins. No role or graph count is a diagnostic.
Independent JSON rechecking matched all 1,023 singleton outputs and all
45 increasing and 28 decreasing witnesses.

The old projection made 64 whole-domain requests and 1,023 additional
singleton requests. The typed adapter required just the 64 domain queries
per traversal, excluding repeat checks. The original query's work, state,
trace and observation limits remain active. After that pass, at most 128
entry results are retained within the query. There are at most 512 adjacent
checks, each using tuples of at most four arguments, plus a consistency
check against the original sorted result set. There is no cross-query table.

| CPU milliseconds for 46 exact queries | First | Repeat |
| --- | ---: | ---: |
| Existing typed integer summary | 25.728 | 17.690 |
| Typed influence | 27.895 | 19.733 |
| Existing public integer summary | 28.664 | 19.087 |
| Existing public summary plus all singleton requests | 243.291 | 229.880 |

One Linux worker pinned to one CPU. Median of five process-time batches
after a warm-up, alternating query and implementation order. Each case
received a fresh Inspector outside the timed section and one immediate
repeat on that snapshot. The old singleton timings include the full query
and skip the external pairing and scoring work. Timings exclude disk I/O,
JSON and oracle generation. Only the old API had public dispatch in this
measurement. These are small classroom batches and a local cost comparison.

For repeatable checks before public integration, the canonical result file
SHA-256 values are
`19db895cdda613a17fb96cf2eda37012f6b02f51b89d656d54494b8861415a0b`
for the old run and
`3d669d48d317242c86c324854f799f24b89d8f4ae22697c6957d0c00d155be7e`
for the first typed run. The latter can be compared directly with the
`public` mode after integration. This registration covers only the stated
finite Java subset, with no estimates of behavior on other inputs.
