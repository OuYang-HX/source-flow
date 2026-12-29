# Before a selected statement

This protocol concerns executions of two *syntax events* in a single
function's ordinary statement graph. The caller specifies that A should
precede B. [CWE-696, Incorrect Behavior Order](https://cwe.mitre.org/data/definitions/696.html)
in MITRE CWE 5.1 concerns behavior order and its consequences. Choosing
two locations supplies no evidence of an application requirement or of a
consequence. This exercise measures control flow only.

## Registration

The drawing exercises are new, self-contained source strings with a UTF-8
comment before the first location. Do not compile, import, or execute them.
Every statement test can take either outcome independently on every visit,
even for a repeated guard. Calls denote atomic steps with ordinary
continuation. Return, break and continue have their usual statement edges.
An unreachable statement remains a structural question even in a language
with static rejection of certain unreachable statements. No value, type,
feasibility, exception, reentrancy, side effect or termination claim follows.

An observation ends at B, before executing B. On the prefix strictly before
this occurrence record two bits, whether A occurred and whether B occurred.
Over all finite arrivals at B, `all` means only true for the first bit,
`none` only false, `mixed` both and `unreachable` no arrival. Partition by
the second bit for `firstVisit` and `repeatVisit`. A path without B gives
no observation. A missing A and an A that occurs only later can both yield
`none`. With A equal to B the first visit cannot supply its own predecessor.

The independent oracle concatenates event words for 18 hand-authored
statement sequences. It takes the union of alternatives and propagates
control transfers separately. Each pre-tested loop needs at most three
laps for this observation. In a prefix ending at the observed B, erase
completed laps containing neither the first A nor the first B of the
prefix. Removing a lap preserves both bits since future tests are free.
At most two earlier laps and the lap containing the observation remain.
The same argument applies inside nested loops. Every prefix in these
templates can be extended to a finite word by taking available loop exits.
This bound relies on independent tests and these templates. It does not
bound how many times a program can run. A separate check compares five
laps. The oracle never inspects the analyzer's graph.

Each plan has two sites x and y and four directions xy, yx, xx, yy.
Every third plan uses ordinary assignments, the rest use calls selected as
whole statements or whole standalone call expressions. The renderings
are JS, TS, TSX, ArkTS, Java, Python, Go, C and C++. The same underlying
plans occur in several languages. Report the 738 queries as correlated
checks, including 90 unknown controls, over 120 distinct source texts.
The controls per language comprise six malformed or stale contracts, two
partial locations, a different function and a source over 16 KiB.

| Partition | all | none | mixed | unreachable | unknown |
| --- | ---: | ---: | ---: | ---: | ---: |
| Overall | 63 | 270 | 261 | 54 | 90 |
| First, modeled | 63 | 441 | 90 | 54 | — |
| Repeat, modeled | 207 | 45 | 36 | 360 | — |

The 648 modeled queries require 1,008 distinct event pairs counted within
queries. SHA-256 locks cover compact sorted-key ASCII JSON with a final LF.

* Inputs `8348a260bb0461727da8f5f680e3808d157d496a0fd8947174c6c83949997622`
* Labels `d391cd11d3c337621e392c34cc2879e12c338508648b3a5661d310b699b2a405`
* Prior engine `cbb96f6c1448ea61af6ec2ad942f0f78c87ce5c91b613538a0f19a93dd72bdb0`

## Comparisons and scoring

The baseline projects two answers externally from public `dominance` on
the registered old snapshot. Both use B unreachable, then A unreachable,
then A strictly dominates B. The strict projection abstains otherwise.
The derived projection also searches for a **nonempty** path from A to B.
If such a path exists, reachability of A gives an arrival with prior A
and lack of strict dominance gives one without. Otherwise no prior A is
possible. This is a strong comparison for the aggregate alone. No old API
is expected to certify the new contract controls. Keep those 90 rows
separate as outside-contract. The two baselines share one set of queries.

The candidate is `describe(flow, file, B, unit, contract=OrderContract(file, B, A))`.
All three statuses, both file/line/range/block locations, completeness and
assumptions must match. Require exactly one checked route for each possible
pair of bits. Check each edge against public `control` and derive the bits
again from the route prefix. Any valid route suffices. The expected pairs
come from event words. A control requires an incomplete unknown with a
reason, no anchors, no assumptions and no witnesses. Errors, unresolved
modeled rows, malformed answers, inaccurate locations and incorrect paths
stay in the denominator. No retries, replacement labels, or filtering.

## Reproduction

Use the prior snapshot and the same tree with only `jstring/event_order.py`
added, each with the registered script. Run each step in one process, keep
all first responses, and score only saved responses. Choose an empty
directory for `$D` shared between checkouts. Files are created exclusively.

```sh
python -B -m evaluation.quality.event_order freeze --inputs "$D/q" --labels "$D/y"
python -B -m evaluation.quality.event_order predict --baseline --inputs "$D/q" --predictions "$D/base"
python -B -m evaluation.quality.event_order score --labels "$D/y" --predictions "$D/base" --out "$D/old"
# Switch to the candidate tree.
python -B -m evaluation.quality.event_order predict --inputs "$D/q" --predictions "$D/new"
python -B -m evaluation.quality.event_order score --labels "$D/y" --predictions "$D/new" --out "$D/result"
```

Prediction reads inputs only. Scoring uses saved answers and labels without
analyzing sources. Wall time includes constructing one Inspector per row.
Query times for the baseline include two public fact lookups and both
external projections. Candidate query times cover the direct call with
lazy CFG construction and exclude subsequent witness audit lookups.
These different costs do not constitute a speedup comparison.

## Scope of the implementation

Supply an immutable `OrderContract(file, node, predecessor)` with B as
`node`. Both nodes must belong to one ordinary function in the selected
file's syntax tree. Equal offsets from independent parses do not suffice.
An unchanged tree can be reused across snapshots. An external document
must validate its own snapshot before binding byte ranges to nodes.
The query accepts ordinary atomic statements including simple transfers,
and direct, standalone call expressions. The entire call and its enclosing
statement denote the same event. An argument, branch guard, nested call or
component of a larger expression cannot substitute for the whole event.
The query gives no order between operations within an atomic statement.

The graph is the existing `control` view. Exclude incomplete graphs,
malformed syntax, nested functions, optional calls, suspension, explicit
exception handling and potentially preprocessed C/C++ input. Size limits
are 16,384 file bytes, 2,048 function syntax nodes, 256 blocks and 1,024
edges, subject also to existing CFG depth and construction limits. These
are sufficient conditions for this query's model. A refusal makes no
claim about the program. A positive answer remains conditional on the
listed assumptions, including ordinary continuation of calls.

Search starts at entry with both history bits clear. Observe before
marking each event, then propagate both bits along each structural edge.
Induction on prefix length establishes that the bits equal prior membership
of A and B. Prefixes with the same current block and bits have identical
possible suffixes in this model, so retaining one shortest route per state
preserves every possible event pair, including visits in a cycle. With V
blocks and E edges there are at most 4V states, 4E transitions and four
returned routes of at most 4V blocks each. Following syntax checks and
CFG construction, the additional graph work and space are O(V + E).
The returned block numbers refer to `control` for this unit only.

## First saved observations

The script SHA-256 at registration was
`e84b2afd64b078035e9ea0326aa0475b34970d4a15cb88f0dfedfa4979355a4b`.
The baseline was 0.17.0. Adding only the query module produced engine
`213acb9a907168b1aef60a7802f1210d84573b74a15f7ea254207d1bcacd0c88`.
An initial transport artifact caused source hashing to stop before
analysis. Removing non-source metadata left the registered script and
module unchanged. The following includes every first response.

| Comparison | Modeled matches | Unresolved | Unknown controls |
| --- | ---: | ---: | ---: |
| Strict projection, overall | 126/648 | 522 | 90 outside contract |
| Derived projection, overall | 648/648 | 0 | 90 outside contract |
| Event order with all visits, sites and paths | 648/648 | 0 | 90/90 |

The existing graph sufficed to derive every overall label in this set.
The new API binds events, distinguishes first and repeat visits, and
supplies checked paths. All 1,008 required pairs had a matching witness.
First and independent repeat prediction files were byte-identical.

* Old projections `2b23dd2cd5bae9ef37ca576161d97a5b11f5c706fe57f7e34f1f04458d66b2b3`
* New responses `5de06a675a2f0746f5e10e7eba69499b849772b56cd25d83adb39298f65fe3ed`
* New score `570623b707c25777dff6f7eed3d7dcd7e00df1e5be8747ee6e281f9015be07d0`

In one serial Linux run the old projections took 192 ms wall time
(93.7 ms in 675 paired queries). The first candidate run took 246 ms
(50.7 ms in 738 direct calls), and the repeat took 239 ms (48.8 ms in
738 calls). These are local measurements with different observation costs.

Two subsequent checks are separate from the registered sample. The unit
tests compare all 512 directed edge subsets on three vertices with fixed
entry to the first vertex, for all nine ordered location pairs. This uses
positive-length transitive closure with individual vertices removed, then
decomposes repeated arrivals at the first B. All 4,608 comparisons agreed.
A separate timing exercise inserted 125 consecutive independent conditional
increments between two drawing calls. With 255 blocks and 379 edges,
51 warm queries had a median of 371 µs and a 95th percentile of 544 µs.
One extra conditional exceeded the CFG limit and yielded an unknown.
