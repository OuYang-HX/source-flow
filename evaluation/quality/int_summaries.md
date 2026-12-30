# Exact Java integer summaries on a finite domain

## Registration

This exercise uses only hand-authored layout formulas and inert Java source
strings. Never compile, import or run the Java snippets. The question is
conditional on an ordinary invocation of the selected static method, with
arguments from specified finite intervals. It implies no runtime caller,
input distribution, performance characteristic or diagnostic.

Select the complete `method_declaration`. Pass
`IntSummaryContract(file, node, intervals)` to
`describe(flow, file, node, unit, contract=...)`. Each element of `intervals`
is a pair of inclusive signed Java `int` bounds in parameter declaration order.
Use a tuple of tuples, including the empty tuple for no parameters. The
Cartesian product has one element in the parameterless case. No input range
is assumed by default. Equal offsets in a separately parsed tree do not
establish node identity.

The domain has up to four parameters and 128 input combinations. At a binary
`+`, `-` or `*`, form the mathematical result from the **already converted**
operand values, then retain the Java `int` result. A cast to `byte` or `short`
retains the low 8 or 16 bits interpreted as signed. A `char` cast retains the
low 16 bits as unsigned. Subsequent widening to `int` preserves the resulting
numeric value. Comparisons and branches use the Java values. See Java SE 21
[JLS §4.2.2](https://docs.oracle.com/javase/specs/jls/se21/html/jls-4.html#jls-4.2.2),
[§5.1.3](https://docs.oracle.com/javase/specs/jls/se21/html/jls-5.html#jls-5.1.3),
[§5.6](https://docs.oracle.com/javase/specs/jls/se21/html/jls-5.html#jls-5.6)
and [§15.17–18](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.17).

`values` is the exact sorted set of distinct reachable returns. Each site
also has a file, one-based line, half-open UTF-8 byte span and visit count.
An expression site covers the operation or cast. A branch site is its comparison.
A return site covers the whole statement. Calls include the target method's
name location. Counts include each repeated invocation, including when two
arguments or two helper results are equal. Statically included sites that
never occur on this domain have zero visits and empty numerical bounds.

* `math` holds the extrema before integer reduction at arithmetic or cast
  sites. `result` holds the extrema afterward, or the returned extrema at
  call and return sites. Extrema describe bounds and allow holes. Bounds
  with absolute magnitude at least 2 to the 53rd power use decimal strings.
* `changed` counts visits at which the numerical value changed. `preservation`
  is `all`, `some`, `none` or `unreachable`. This property is local to that
  operation. A later operation can restore an earlier value.
* Branches report true and false visits. An unknown query withholds the
  entire set of values, parameter locations, sites and assumptions.

Review exports should omit `values` and each site's `math` and `result`
when numerical data must remain private. Counts can also reveal the input
domain's cardinality and properties of branches. Omit `inputs` and `sites`
for a summary without counts. No supplied interval endpoints, identifiers
or source fragments are copied into a separate result field.

## Independent oracle and scoring

Each formula has hand-authored Python mathematics and a separate marked
Java spelling. A marker stack computes nested byte ranges while assembling
text. The oracle enumerates every supplied tuple independently and reduces
with bit masks. It does not parse expressions or consume engine arithmetic,
bindings or control flow. The 19 formulas cover repeated operands, negative
inputs, products, cancellation, guard comparisons, early returns, casts,
repeated calls and nested helpers. Multiple domains exercise the same
expressions. Results from these correlated inputs describe this subset only.

The 169 requests include 116 modeled queries and 53 mandatory abstentions.
There are 989 modeled argument combinations, 543 static site records across
queries and 4,652 total visits. Among 197 arithmetic and cast records,
124 preserve every value, 25 preserve some, 31 preserve none and 17 are
unreached. The oracle records 321 changed visits across 45 requests. The
controls include invalid domains, selection and snapshot mismatches,
overloads, hidden names, even an unvisited unknown call, unsupported types,
recursion, incomplete control flow and resource ceilings.

The reference supplies the same finite arguments through a fresh, separate
constant caller per tuple and queries public `state` on the call expression.
Check each returned integer against the independently calculated return.
A query counts as matched only if all its inputs are matched. This projection
measures recoverable return values, without a native interval contract or
site-level comparison. The 53 controls remain outside the reference comparison.

The candidate receives the original source with only the interval contract.
Require the exact values, input count, assumption list, all site records
in increasing (start, end) order and parameter locations. Count failures
of shape, completeness, repeatability, selection, ranges, counts or binding,
including every missing answer or exception. Require a cleared unknown with
a reason for a control.

| Artifact | SHA-256 |
| --- | --- |
| Inputs | `e9bcbfd1da7e3bb630c52610ed04975537a1506d54174b0fb87f56985d4e202a` |
| Labels | `4847a40959e6badfcaf4d8832a13154990b41076935746b37ea996e7ec48cc01` |
| Reference engine | `fa453ddea15db7eacdaf96df4e79ebc1a48188e529017a5105bca51a29480e6f` |

Run serially with a fresh directory in `D`. Use the same registered script
on the reference engine with `--baseline` after `predict` and separate paths.
Save the first responses and verify digests before scoring.

```sh
python -B -m evaluation.quality.int_summaries freeze --inputs "$D/q" --labels "$D/y"
sha256sum "$D/q" "$D/y" evaluation/quality/int_summaries.py
python -B -m evaluation.quality.int_summaries predict --inputs "$D/q" --responses "$D/r"
sha256sum "$D/r"
python -B -m evaluation.quality.int_summaries score --labels "$D/y" --responses "$D/r" --out "$D/score"
python -B -m unittest tests.test_int_summaries
```

## Implementation and limits

Use a `DataFlow` with the same snapshot's `TypedCalls` resolver and unit
lookup. The query binds to one error-free Java source, containing one
ordinary class with only method declarations. The selected method and every
syntactically called method must be static, return `int` and have only
plain `int` parameters. Method names must be unique across the class.
Each analyzed body permits blocks, initialized single `int` declarations,
simple comparison-based `if` statements and returns. Expression leaves
are parameters, previously initialized locals, decimal integers or a
direct unqualified call to a method of that class. Parentheses, signed
decimal literals, the three arithmetic operations and the three casts
above are supported. All results assume well-formed Java and ordinary
completion of the invocation environment. No class loading, validation
by a compiler or inference about a caller occurs.

The query checks all syntactic branches and targets before summarizing any
input. Even an unvisited unsupported expression blocks the whole query.
It uses existing declaration bindings, control-flow edges and fixed-width
integer projections. For each input tuple, the known operands select the
unique successor at each comparison. An acyclic chain of method summaries
then gives the return and the visited operations. Within a query, the cache
key pairs a method declaration with its entire ordered argument tuple.
Reusing an entry replays all observations and charges the original work.
An error or exhausted limit clears even previously accumulated evidence.

| Scope | Upper limits |
| --- | --- |
| Single source | 32,768 bytes, 4,096 syntax nodes, 12 methods |
| Each analyzed method | 1,024 syntax nodes, 32 slots, 64 control blocks, four parameters |
| All analyzed methods together | 16 static comparisons, 24 call sites, 64 sites of all kinds |
| Nesting | 32 expression edges, six call edges, 256 syntax nodes in a call |
| Dynamic | 128 input tuples, 512 distinct method and argument states, 256 observations per invocation including nested calls, 8,192 total root observations |
| Work | 32,768 charges for method syntax sizes, expression checks, invocations and term visits including cache replays |

After bounded index lookups, work is proportional to the checked syntax,
charged expression visits and observations, plus sorting the site and
value sets. Storage includes one trace per memoized state and a list of
observations per site. Both are request-local. The index and control graph
can be reused by the same snapshot. No arithmetic answers or domain
assumptions are added to ordinary scalar facts.

## Recorded runs

The reference on the fixed engine correctly recovered 555 of the 989
individual constant-call results, leaving 434 unresolved. It recovered
every result for 55 of the 116 modeled requests. Of the other 61 requests,
45 had a change of value at an operation and 16 did not. The candidate's
first responses matched the full expected sets and all 543 site records for
116 of 116 modeled requests. All 53 controls were unresolved as prescribed.
Each response matched a second request on the same snapshot. The candidate
check compares the whole **set** of returns and site aggregates. It does
not score a mapping from each input to an output.

Additional probes following the first run exposed five false claims
outside the registered denominator. The parser accepted conflicting
access modifiers on the selected declaration and on a helper, a local
declaration immediately inside an unbraced `if`, a restricted class name
and an unqualified `yield` call. The revised checks follow
[JLS §3.8](https://docs.oracle.com/javase/specs/jls/se21/html/jls-3.html#jls-3.8),
[§8.4.3](https://docs.oracle.com/javase/specs/jls/se21/html/jls-8.html#jls-8.4.3)
and [§14.4.2](https://docs.oracle.com/javase/specs/jls/se21/html/jls-14.html#jls-14.4.2).
All five now abstain. Two ordinary counterparts remain exact. These are
regression checks only. Registered response rows remained identical,
including reasons. A fresh-process replay of the revised implementation
reproduced the entire response and score files byte for byte. Ten unit
tests passed.

Serial observations on Linux, Python 3.13.18, Tree-sitter 0.25.2 with the
Java grammar 0.23.5 are shown below. First-query totals exclude fixture
construction. The reference times the public state lookup for each
constant caller. The candidate times the direct summary query after
selection. Wall times include query preparation and, for the candidate,
repeat checks. Different operations and call counts preclude a speed ratio.

| Run | First queries | Sum of first queries (ms) | Prediction wall time (ms) |
| --- | ---: | ---: | ---: |
| Reference | 989 | 390.711 | 497.397 |
| First candidate | 169 | 58.070 | 192.054 |
| Revised | 169 | 57.590 | 188.327 |
| Revised replay | 169 | 67.006 | 203.022 |

In a fresh process on this snapshot, importing `jstring` left the module
unloaded. Explicitly importing the contract added just `jstring.int_summaries`
among project modules in 3.51 ms. In a separate check, after one warm-up,
21 identical queries with 128 inputs and two equal calls to a squaring
helper had a median of 1.176 ms. Each invocation of the helper contributed
its own observations. These are single-machine observations.

| Recorded artifact | SHA-256 |
| --- | --- |
| Frozen generator and scorer | `b3fd5982d5f09776f57efbb93fc3d66f14e8cbece89c23726712af6a1aa12aa1` |
| Reference responses | `188cf85c1532768d40638563bb8f6a88887817149a5c947f64947bb59f103a68` |
| First module | `d7e6e28f35e67b09834b7f75bfe7f1353b0e1ad1a063fda70db5417d5a04150e` |
| First responses | `914eca432f82170afc5caa363a6da04468656f4a58dda0184ee266d4b978ed20` |
| Revised module | `004cc75c64c8c5e8720fa50d4f7b6ad181422e588ed028e807b0ef4720a6ddab` |
| Revised engine | `07472fbcc392b95ccfebb84687fa79366745b4c0bb13cdb930baec1ef23713ea` |
| Revised and replay responses | `0cc40962d6250fd395072ffe336d65190cc654c7e96377e8230eb710b1cb3490` |
| All candidate scores | `21e9956af1c9eb1022caf63bcc831f6f36775b8120582214adf37563bf95ceef` |

Response hashes include the engine fingerprint. A different engine
snapshot may change the file hash even with identical response rows.
