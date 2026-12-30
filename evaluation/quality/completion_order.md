# Statement order at function completion

## Preregistered protocol

This exercise concerns statement visits in one ordinary Java method or Python
function. Inputs are inert classroom drawing notes. Generation uses only string
layout, hand-labelled statement traces and a Tree-sitter syntax check. No
example is compiled, imported or executed. No meaning is assigned to a name.

The input manifest has SHA-256
`4bf91af1b722bd2006144c43d0972a265531abe8a148a0d140ba2e1dd3b3896a`.
It covers 92 distinct snapshots, 43 Java and 49 Python, with exactly one
contract per snapshot. A separate edit track contains four versions in each
language. Preserve all errors, incomplete answers and erroneous claims in the
denominator. Boolean rows, repeated queries and edits are never extra examples.

| Language | all | none | mixed | unreachable | must remain unknown |
| --- | ---: | ---: | ---: | ---: | ---: |
| Java | 17 | 6 | 13 | 2 | 5 |
| Python | 19 | 6 | 14 | 2 | 8 |

### Question and evidence

Select a complete atomic statement A and one to four **distinct** later
requirements in the same function. Each input starts from function entry.
Paths skipping A do not contribute. On other paths, observe the designated
statements in the order given, strictly after A, allowing intervening events.
An earlier occurrence of a required event never counts. Observe visits to
return and throw statements before dispatch, even when a later cleanup
overrides the pending transfer. Reaching the end, returning a value or
propagating an exception all count as leaving this function. Nothing is
inferred about a caller.

The result is `all`, `none` or `mixed` according to the proportion that
complete the ordered list. Empty conditioned domains are `unreachable`,
including within each of the three exit categories. `unknown` is incomplete.
Only finite Boolean inputs in declaration order are considered. Identical
parameter reads stay correlated. Ordinary statement and constructor evaluation
must complete except for the modelled explicit transfers. Standalone calls
have an explicit normal, side-effect-free continuation assumption. Python
requires ordinary built-in Booleans, stable name lookup and unshadowed
exception types. Java uses standard types in a complete supplied environment.

For each exercised vector, the oracle records the ordered atomic statements,
the final transfer and, if applicable, the originating throw location. Hand
traces are supplied directly in lexicographic Boolean order, false first.
One letter denotes one unique statement in the rendered text. The suffix
`/.` denotes fallthrough, `/N` a completed return, and `/X`, `/Y`, `/Z` a
propagating object identified by its original throw. The checker uses ranks in
the handwritten trace to establish strict order. It does no branch evaluation,
exception matching or source-level simulation.

A complete answer must have the exact selection, ordered anchors, conditioned
counts, exit breakdown, reached input vectors, visited anchor indices, matched
prefix lengths, completions and outgoing identities. Check one coordinate
witness for every pair of completion and matched length using its first input.
The scored witness projection includes all executed writes, standalone calls,
returns and throws, even when absent from the contract. Branch, handler and
cleanup annotations are diagnostic and separately tested. Incomplete answers
need reasons and must leave no paths, anchors, counts or exit claims. The open
group covers loops, unproved evaluation, unsupported guards, oversized Boolean
domains and uncertain exception or function semantics. Unknown answers in
the closed group count as misses.

References for the model are [JLS 25 §14.20](https://docs.oracle.com/javase/specs/jls/se25/html/jls-14.html#jls-14.20.2),
[Python 3.12 try](https://docs.python.org/3.12/reference/compound_stmts.html#the-try-statement)
and [Python 3.12 raise](https://docs.python.org/3.12/reference/simple_stmts.html#the-raise-statement).

### Independent comparisons

The frozen pre-change engine has SHA-256
`764d957010f6a1243b1526d356f8be9daa216084fc02983801101b6513f96bce`.
Run `event_protocol` at the ordinary exit with a monotone state per matched
prefix. State zero skips A and is excluded from the projected status.
Record `exception_routes` independently at every explicitly marked throw.
Retain a projected order only for available complete traces with one
consistent status. The two observations have different path models and
cannot be pooled or credited as exact answers to this experiment.

For each version, measure new snapshot plus query and same-snapshot repeat
separately. Compare all six incremental results with fresh snapshots and
reread all eight old versions after the last update. Repeat the main inventory
in reverse order, retaining all rows. Output paths must be new. The candidate
uses `Inspector.assess` once registered, or the same underlying independent
`describe` entry point during development.

```sh
python -B -m evaluation.quality.completion_order freeze --out inventory.json
# Run in the isolated baseline checkout before adding the candidate module.
python -B -m evaluation.quality.completion_order baseline --out baseline.json
python -B -m evaluation.quality.completion_order baseline --reverse --out baseline-reverse.json
# Run against the candidate checkout.
python -B -m evaluation.quality.completion_order candidate --out candidate.json
python -B -m evaluation.quality.completion_order candidate --reverse --out reverse.json
python -B -m unittest discover -s tests -p test_completion_order.py
```

## Implementation and limits

`describe(flow, file, node, unit, contract=CompletionContract(file, node, following))`
takes current-tree nodes. The corresponding public contract for
`Inspector.assess(file, start, end, fact="completion_order", contract=...)`
contains only `{"following": [{"start": 42, "end": 47}]}`, with illustrative
offsets. Use exact half-open UTF-8 byte ranges in one file for whole statements,
including the Java semicolon. Statement A is the selection. All anchors are
distinct. An unbound contract, a cross-function position, a partial expression
or a duplicate anchor yields no order claim.

`kind="completion-order"` and `scope="current-function"` identify the answer.
`anchors` lists A first. The zero-based indices in `executions[].events`
include any visits before A. `matched` counts only the required prefix
strictly after A. The response includes a separate status and counts for
each completion kind. The `steps` in each witness give the statement and
condition locations, branch decisions, exception origins, handler effects,
and pending and final transfer effects. Fresh exceptions from different
statements have different origins even when their class names match.

The implementation reuses the structured transfer and built-in exception
model of `exception_routes`. It follows one path for each Boolean assignment.
It supports ordinary Java methods and top-level Python functions with at most
six Boolean arguments, local Boolean updates and reads, short-circuit Boolean
expressions, equality on Booleans, literal stores, direct standalone calls,
early return, explicit throws, handlers and cleanup. Branches use actual
parameter values, including repeated reads. Unsupported control, unconfirmed
values on any reached path, uncertain exception types and exhausted budgets
return unknown. No interprocedural call, implicit failure, asynchronous
exception or resource-management inference is provided. Calls in this
fragment are opaque and require the stated continuation assumption.
Ordinary Python local names cannot be presumed callable.

A file has at most 8,192 syntax nodes and 262,144 bytes, with stricter
limits inherited from language-specific binding checks. A function has
at most 2,048 syntax nodes. Shared accounting permits up to 8,192 charged
operations and depth 16, up to 96 steps per input and at most 2,048 units
per function including a base charge, paths and their steps. The inherited
Java type index uses the resolver's snapshot budget. Analysis runs only on
an explicit query. The snapshot-owned, function-keyed LRU stores up to 32
results with a combined weight of 4,096. Different contracts share the path
table. Returned records are detached. Coordinates include the supplied file
label. Witnesses carry Boolean choices and standard exception names, never
statement text, local identifiers or literal values from the supplied source.
The AST and its owning snapshot remain local to the process.

## Recorded observations

Results below were acquired in an isolated single-process Linux checkout
before public dispatch was added. The evaluation harness used the independent
`describe` branch. Preserve the exact input digest and record a fresh engine
digest if dispatch or unrelated modules change later.

| Track | Java | Python |
| --- | ---: | ---: |
| Prior independent-condition exit projection available | 15 / 43 | 15 / 49 |
| Prior deterministic throw projection available | 7 / 43 | 9 / 49 |
| Candidate exact, closed group | 38 / 38 | 41 / 41 |
| Candidate unknown, protected group | 5 / 5 | 8 / 8 |

The prior normal-exit status agrees with 14 closed cases and differs on 10.
Six more graph projections concern controls outside the new model. All 16
deterministic throw statuses agree on the overlapping question. These
comparisons do not assess the old facts against a new contract.

Across the 79 closed cases, 124 of 162 input vectors reached A. Of those,
62 fell through, 28 returned and 34 propagated an exception. All six updates
equalled cold queries and all eight saved versions were unchanged. The two
open edit versions returned unknown. Forward and reversed responses agree
throughout. Eleven unit tests passed, including checks for different
contracts on the same function and changing a Java type in another file.

Two later, separate boundary probes revealed an optimistic assumption about
a Python standalone call when a future local assignment or a deleted except
alias hid the callee. The first version said all. The correction checks
lexical local bindings for such calls and returns unknown in both probes.
All frozen cases and their exact serialized evidence were unchanged.

| SHA-256 | Digest |
| --- | --- |
| Baseline responses | `689c8045a31265d565c81d0f0fe48f7646a31ee0fc206707118c121a24b50581` |
| First candidate engine | `59793974bd424ecd986fb2de3efd91af078f932d7962f7d2d6a54fbcf30a8f89` |
| Revised candidate engine | `4693b987275d146f7b6b2411d2b289cd81e2305a821182dcf9903875443171e0` |
| First and revised responses | `46f4f46fa63c642282b7de145820914257aab96c5f52a25d22812f0ff72e7b9b` |

Forward totals over 92 fresh snapshot-and-query operations were 77.251 ms
for the two old observations and 85.414 ms for the revised candidate.
Repeated queries took 5.248 and 5.910 ms respectively. The reversed
candidate totals were 87.363 and 6.304 ms. These local observations include
first-use loading and differ in both API surface and output size. They
establish neither relative throughput nor latency guarantees.
