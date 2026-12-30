# Boolean paths to a selected assertion

## Question and language assumptions

Given one whole assertion in a small classroom function, what happens on
each permitted Boolean input if assertions are enabled? What if they are
disabled? These are two conditional analyses. No runtime configuration is
inferred. Never run, compile, import or evaluate the source strings.

* [Java SE 21, JLS §14.10](https://docs.oracle.com/javase/specs/jls/se21/html/jls-14.html#jls-14.10)
  specifies both assertion modes. Assume the containing class has completed
  initialization and a single status applies to its assertions. Before
  initialization completes, different rules can apply. Only primitive
  `boolean` parameters and locals enter this model. Boxed values, unboxing
  failures and user-defined message conversions are outside it.
* [Python 3.13, §7.3](https://docs.python.org/3.13/reference/simple_stmts.html#the-assert-statement)
  describes assertion tests under the usual built-ins. Assume every actual
  argument is exactly a built-in `bool`. A type annotation cannot establish
  that fact. The disabled scenario omits assertions as with
  [`-O`](https://docs.python.org/3.13/using/cmdline.html#cmdoption-O).
  A disabled observation only marks control crossing the original source
  position. It does not indicate execution of an optimized-away instruction.

Assume ordinary primitive evaluation and successful construction of
`AssertionError`. A failure leaves the selected function in this handler-free
subset. A caller could catch the error. Nothing is inferred about its caller,
process termination, or behavior after a passing assertion. Earlier assertions
in the same function use the same mode. The result covers only the specified
Boolean inputs. It gives exact counts within each scenario and makes no
frequency estimate or claim about other arguments.

## Selection, rows and evidence

Select the exact `assert_statement` with `describe(flow, file, node, unit)`.
Without a contract use the complete Boolean domain. With
`contract=AssertionContract(file, node, inputs)`, supply a nonempty tuple of
distinct complete Boolean tuples in parameter declaration order. These
tuples express an arbitrary finite precondition, including correlations.
Bind the node in the current tree. The function accepts at most eight
parameters. A row number has bit i set exactly when parameter i is true,
counting from zero. A function with zero parameters has one row numbered
zero with an empty argument vector. Explicitly selecting that domain uses
`((),)`. Parameter evidence gives file, one-based line and half-open UTF-8
byte span, without names.

`universe` is 2 to the power of the parameter count. `inputs` counts the
chosen rows. Each mode partitions these rows into six disjoint outcomes.

| Outcome | Meaning |
| --- | --- |
| `passed` | The selected test was true. |
| `stopped` | The selected test was false. |
| `skipped` | Control crossed the disabled assertion's source position. |
| `earlierStop` | An earlier enabled assertion failed. |
| `returned` | The function returned before reaching the selected position. |
| `bypassed` | Control fell through to the end without reaching that position. |

`reached` counts the first three outcomes. `checked` counts the first two.
With no arrival, the verdict is `unreachable`. Otherwise it is `skipped`
for disabled assertions and `always-pass`, `always-stop` or `mixed` among
the enabled arrivals. Unsupported analyses return `unknown` for both modes,
with no partial counts, path evidence or input assignment. For each nonempty
group choose its smallest row as a reproducible witness. Include each visited
branch condition, whole write, earlier assertion and final event up to the
observation, with the computed Boolean or null for disabled checks and bare
returns. The trace describes statements, without expanding subexpressions.

**Review boundaries.** `enabled.rows` and `disabled.rows` encode actual argument
choices in the exercise. Both `witnesses` fields contain argument vectors and
path values. Omit these four fields when exporting a summary without assignments.
Locations, assumptions, verdicts and aggregate counts suffice for that purpose.

## Registration

The oracle is a standard-library-only algebra over hand-authored drawing
plans. Each expression has a separate mathematical truth function and two
source spellings. For every permitted row it follows the branches directly,
updates a scalar environment and stops at the observation or an earlier
transfer. It never uses engine syntax, IR, CFG, shared operators or source
execution. Evidence coordinates are calculated while appending UTF-8 text.
Label and input hashes cover sorted-key compact JSON with a trailing newline.

There are 554 requests on 206 distinct source strings. The two languages
share plans, and several contracts can select the same assertion. These
are correlated checks. The 492 modeled requests comprise 166 full domains
and 326 explicit subsets. Across both modes, 4,892 input evaluations
require 1,578 representative paths. Enabled and disabled reach counts differ
in 192 requests. The 62 controls cover unsupported control flow, dynamic
expressions, incomplete bindings, detail messages, identity and input errors,
budgets, and partial selection. One Java Unicode translation control is
explicitly rejected before an AST exists. It stays in the inventory as
`source-rejected`, outside the module's exact-answer count.

| Mode | Passed | Stopped | Skipped | Earlier stop | Returned | Bypassed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Enabled | 604 | 548 | 0 | 582 | 526 | 186 |
| Disabled | 0 | 0 | 1,640 | 0 | 620 | 186 |

The enabled verdicts are 124 always-pass, 78 always-stop, 154 mixed and
136 unreachable. The disabled verdicts are 446 skipped and 46 unreachable.
Score exact query coordinates, completeness, assumptions, parameter locations,
domain, counts, row assignments, verdicts and every representative trace in
both modes. Repeating the same query must give the same answer. Retain all
missing, malformed, unsupported and exceptional responses in the denominator.

The old public `guards` fact is measured on the 166 full-domain queries at
the original test and at a separately rendered ordinary conditional. In this
paired exercise each earlier assertion's false case returns, and the selected
test becomes an `if` condition. Compare enabled pass, failure and nonarrival
counts only. This comparison measures what a separately supplied equivalent
branch could recover for pure tests. It gives no native assertion result and
cannot distinguish reasons for nonarrival. The candidate operates on the
original AST alone.

| Artifact | SHA-256 |
| --- | --- |
| Inputs | `dee3e197a64f96295abb8d37e6c044067ca8f9a6449b5f9c17d486b851c9835f` |
| Labels | `8ad14d5b94b70fd89ab4fc93a5b82cd2e546a6af3eb87680f57e320c5bb19524` |
| Reference engine | `fa453ddea15db7eacdaf96df4e79ebc1a48188e529017a5105bca51a29480e6f` |

Use an empty scratch directory in `D`. Run the same registered script on the
reference snapshot with `--baseline` after `predict` and separate paths. Only
prediction reads the engine. Seal responses before scoring.

```sh
python -B -m evaluation.quality.assertion_paths freeze --inputs "$D/q" --labels "$D/y"
sha256sum "$D/q" "$D/y" evaluation/quality/assertion_paths.py
python -B -m evaluation.quality.assertion_paths predict --inputs "$D/q" --responses "$D/r"
sha256sum "$D/r"
python -B -m evaluation.quality.assertion_paths score --labels "$D/y" --responses "$D/r" --out "$D/score"
python -B -m unittest tests.test_assertion_paths
```

## Implementation and bounds

Use an isolated top-level Python function or a single ordinary Java void
method in an isolated class. The grammar covers pure Boolean literals and
local names, grouping, negation, short-circuit conjunction and disjunction,
binary equality and inequality, plain Boolean writes, branches, bare returns,
and assertions with an optional short plain string detail. Validate both
arms of the syntax even if a short-circuit test skips one. Reject effects,
dynamic test or message evaluation, handlers, loops, ambiguous bindings and
unsupported annotations. Only evaluated operands require a defined value on
that row. Validation covers this subset and does not certify compilation.

The ordinary CFG treats assertions as opaque. A private view admits them
as statements and exposes the validated test for the existing instruction
read accounting. It leaves the shared CFG and instructions unchanged. The
query reuses the `guards` input masks, primitive evaluation, local stores
and work limits. A row bit represents one complete valuation. On each branch
the true and false masks partition the current mask. Enabled assertions
split it again, ending false rows immediately. Disabled checks propagate
the current mask unchanged. Induction on the acyclic path shows each row
has its unique outcome. The solver verifies disjointness and coverage.
If either mode lacks a proof, both are withheld. A linked trace records the
true mask of each visited test or write for later witness extraction.

The source is bounded by 16 KiB and 2,048 syntax nodes. There are at most
128 CFG blocks, 64 local slots, 256 input rows and 32,768 shared guard work
units across both modes. The guard engine also limits expression depth and
evidence sites. Each input reaches each block at most once per mode. Even
without grouping, at most 2 × 256 × 128 block visits are possible before
the tighter work limit. Disjoint masks often share one visit. At most five
enabled and three disabled representative paths are returned. A path has at
most one observation per visited statement or condition.

## Saved observations

All 492 modeled requests matched in the first run and after review. Their
1,578 representative paths matched all 3,472 recorded steps. All 61
module-level negative controls returned complete abstentions. Including
the separate Java parser rejection, the exact-answer count is **553/554**.
The old `guards` fact was unresolved on all 166 original assertions. The
separately rendered branch exercises matched 166/166 enabled-mode count
triples. The reference comparison leaves 388 rows outside its scope.

| Run | Calls or pairs | First calls combined | Predictor wall time |
| --- | ---: | ---: | ---: |
| Reference, paired public queries | 166 | 94.897 ms | 143.540 ms |
| First candidate | 553 | 138.359 ms | 437.343 ms |
| Reviewed candidate | 553 | 136.569 ms | 433.125 ms |
| Independent replay | 553 | 138.391 ms | 440.973 ms |

These single-process observations have different timing scopes. Each reference
pair uses two public guard lookups. The candidate measures only the first
direct call per prepared selection. Candidate wall time includes parsing,
repeat queries and response conversion. Independent replay produced
byte-identical reviewed responses.

After the first run, six supplementary subcases exposed permissive declaration
checks. They covered a write to a final Java parameter, a nested redeclaration,
a synchronized method, a Python function shadowing an assertion built-in, and
two unmodeled return annotations. The revision rejects those forms while
preserving disjoint sibling declarations and read-only final parameters. In
the registered data only two abstention reason strings changed. All scores,
states and witnesses stayed fixed. All eleven final unit methods passed.

One separate timing probe used eight independent Boolean parameters, each
toggling a local on its true branch, then asserted that local. All 256 rows
partitioned equally into pass and stop. Eleven warm calls had a median of
6.08 ms. Adding 48 more writes after the branches exhausted the shared work
budget and withheld both answers. This probe is outside the registered set.

| Artifact | SHA-256 |
| --- | --- |
| Frozen script | `3778e0b156cdcf5e8bac05e6f67075d996a45c71c8be987ebd2f954d3e1f3c96` |
| Reference responses | `89514993fbdacc340f3269dd16c52fa4113f32b6ec0cc3d7f6b4f17d0fa93265` |
| First module | `9212feb3345be6056f7a39e641c2e3a31e972c90c11cdf86e0b88c11acd30960` |
| First responses | `1739d93e887fdcc27243e590f46126e62996cf1db41d3743bd15c7bc8e55e710` |
| Reviewed module | `a1d8b437ae4a684c75cf1b078eedf35069efe8d887f8a3868c9886b0e1265729` |
| Reviewed responses | `d079abf651eddbe2e3a05aa8d956801cab4a09b9936a7b327561841b012cfdde` |
| Candidate scores | `c71c769297627b967305712da5f23e242236f0b555e5463ab926cb2c523c5e9b` |
