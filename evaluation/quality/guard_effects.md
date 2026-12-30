# Guard effects on small Java methods

An explicitly requested supplementary fact for teaching examples with writes in an `if` guard. The existing `inferred_constraints` answer always stays intact. The [public query](projections.md) as of 0.30 is `view.at(file, start, end, facts="guard_effects")`. The direct call below also accepts explicit analysis limits.

## Call contract

```python
# Resolve an exact selection in an existing Inspector snapshot.
from jstring.structure import enclosing

node = view.evaluator.exact_node(file, start, end)
prior = view.at(file, start, end, facts="inferred_constraints")["facts"]["inferred_constraints"]
supplement = None
if requested and node is not None and prior.get("complete") is False:
    from jstring import guard_effects
    unit = view._unit(enclosing(node), view.evaluator.language_of(file))
    supplement = guard_effects.describe(view._ensure_flow(), file, node, unit)
```

The direct interface takes the existing flow, file, exact node and unit. Select an entire ordinary static method or an evaluated expression within it. Declaration names, assignment targets, statements, malformed trees and units from other snapshots are outside the contract. UTF-8 byte coordinates are zero-based and half-open. Lines start at one. Positions are relative to the selected file.

* A finite result reports `storageType`, sorted `values`, integer hull `interval` where applicable, parameter positions and ordered `rows`. Holes in a hull are visible in the separate support. Java boolean values stay booleans.
* `inputs` covers the full product in declaration order with false first. The empty parameter product has one input. The disjoint counts `normal`, `unreached` and `abrupt` describe the selected observation. `failures` separately counts method-level zero-divisor interruptions. An earlier subexpression can complete normally even if the enclosing method later fails. A later site never entered is unreached.
* Rows retain original parameter values, the observation, method termination, normal return location and ordered events. Declaration/assignment stores carry the position of the bound slot. An update records the value stored even when its postfix expression returns the old value. Compound assignment retains the saved left value across a right-side write. Logic records the left value and whether the right operand was entered. Branch and ternary decisions have distinct positions.
* Empty support gives an incomplete answer with no value or interval and preserves the completed census. Any missing proof, unsupported shape, invalid limit or budget exhaustion discards all partial rows. A malformed source may have no exact node at all. Upstream selection failures must remain visible.

## Scope and cost

The method has zero through four plain boolean parameters and an int or boolean return, under the assumption of ordinary entry with independent primitive inputs. One plain class may contain up to twelve uniquely named methods. Only the selected method body is analyzed. Source validity outside this fragment is assumed. There is no class initialization model. Locals must have a single declaration with an initializer, use distinct ordinary ASCII names, and resolve to simple local or parameter slots in the existing Bindings index.

The validated fragment includes blocks, if/else, returns, primitive assignments, decimal int tokens from zero through 2147483647, boolean literals, unary signs and negation, comparisons, short-circuit AND/OR, matched primitive ternary arms, prefix/postfix increments and decrements, and int addition, subtraction, multiplication, division and remainder including their compound forms. Int operations reuse the existing 32-bit arithmetic helper. Zero divisors interrupt only the active evaluation before the failed store. See [JLS 21 expressions](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html) §§15.7, 15.14–18, 15.20–21, 15.23–26 and [statements](https://docs.oracle.com/javase/specs/jls/se21/html/jls-14.html) §§14.9 and 14.17. No Java source is executed, compiled or imported.

Validation covers both arms even if one is skipped for every input. The shared CFG supplies statement edges and guard nodes. All statements and edges must match the allowed syntax and have structural coverage. Actual paths are then determined per input. Calls, fields, missing or shadowed declarations, final parameter writes, casts, loops, handlers, escapes, other numeric types, Unicode escape preprocessing, unsupported literals, implicit projections and effects outside the local frame remain unknown.

Source is bounded to 32 KiB, 4096 syntax nodes total and 1024 method nodes. There are at most 32 slots, 64 CFG blocks, expression depth 40 and statement depth 32. Lowerable positive integer limits `max_work=32768`, `max_inputs=16` and `max_evidence=96` cap analysis charges, valuations and distinct syntactic event sites. A setup charge uses the method syntax-node count. Each visited CFG step, term and emitted event costs one additional unit. The existing bounded scope, parser, CFG and binding checks have their own limits. No back edge is supported. After those checks, analysis takes linear time in the method plus the visited terms and events for up to 16 valuations. Each input visits any individual event site at most once. The module adds no retained cross-query state. Repeated direct queries reconstruct the local plan.

## Locked evaluation

The signed-off unit of comparison is a query. The file `protocols/pre-registration.md` records all inclusion and scoring rules. Input, oracle, truth and scoring were locked before baseline predictions. The 72 queries use 62 unique source texts. Thirty-two modeled selections have 85 rows including 71 normal, nine unreached and five abrupt observations. The frozen ledger digest is `9087d734ad67883eb93163ed1f88f289eaba0979dbd1d5768dcb5fe5f61477a8`. The reference invoke28 engine digest is `6ea81e7b2060e99837f56458365dc22a4f537bd6ed3f9e8c7070631f68d7508a`.

| Frozen stratum | Queries | First pass | Revised pass |
|---|---:|---:|---:|
| Nonempty finite support and ordered evidence | 28 | 25 | 28 |
| Empty support and ordered evidence | 4 | 3 | 3 |
| Static exclusions | 26 | 25 | 25 |
| No conditional write | 5 | 5 | 5 |
| Limits | 9 | 9 | 9 |
| Total | 72 | 67 | 70 |

The original inference returned unknown for all 23 comparable nonempty integer targets. The optional query proved 20 initially and 23 after a CFG correction. The 49 other cases are outside this direct integer comparison. Three ternary guards were initially declined because the CFG caches reachability before its choice-aware view suppresses the opaque expression warning. The revision independently checks structural coverage on the validated edges. No prior pass regressed. No unexpected finite value claim was observed. Across all 72 queries, all old responses were unchanged and all three arms matched their reverse-order replay after excluding durations. Ten supplemental regression tests passed separately.

Two original mismatches stay scored as failures. In `rhs_skipped` the hand trace omitted the outer decision on one input of a left-associative OR chain. The final operand remains skipped. In `broken` a syntax error prevents exact node selection, and the harness records a selection error where its score expects an ordinary refusal object. Neither mismatch is a finite value claim. No label, denominator, selector or score was adjusted after seeing predictions. These are small development exercises with manual expectations.

## Observed CPU cost

All measurements are local process CPU on a single core at nice 15 with Python 3.13.5, tree-sitter 0.25.2 and tree-sitter-java 0.23.5. Inputs were inert texts. Cold here means the first query after inspector construction with imports already warm. Costs exclude creating the inspector. Within-query medians use three fresh and eleven warm observations. The table takes their median and nearest-rank p95 across 28 nonempty queries, in microseconds.

| Operation | Cold median | Cold p95 | Warm median | Warm p95 |
|---|---:|---:|---:|---:|
| Direct optional fact | 348.71 | 543.73 | 188.06 | 327.95 |
| Existing inference then optional fact on unknown | 609.04 | 871.00 | 209.76 | 344.74 |

The first timed query of the revised raw capture also loaded the module and dependencies, taking 15.02 ms. The mixed benchmark saw the original warm default median at 16.34 µs and the interleaved default at 23.30 µs for all 72. A separate follow-up ran the unchanged original query alone in four fresh ABBA processes without importing the optional module. Seven batches of 25 invocations per selection gave 11.61 and 11.99 µs overall. On the five controls without a guard write the corresponding medians were 13.43 and 13.34 µs. All default module source files matched the original hashes. Differences in run order and interpreter state limit microtiming comparisons. There is no claimed speedup or new macro benchmark threshold.

## Independent reproduction

From the extracted evidence bundle, provide absolute paths to the clean invoke28 tree, the existing matching Python executable and a new private output directory. The checker copies only the reference package, leaves the source tree intact and verifies archived results before rerunning all six report sets and the focused unit tests. No Git command, package installation or Java tool is involved.

```sh
taskset -c 2 nice -n 15 sh protocols/check.sh "$ORIGINAL" "$PYTHON" "$NEW_OUTPUT"
```

For a timing repeat, run from the unpacked bundle. Use the copied engines made by the preceding check. Replace the output names for each repeat. The original timings remain available in the bundle.

```sh
PYTHONPATH="$NEW_OUTPUT/baseline:$PWD" taskset -c 2 nice -n 15 "$PYTHON" -B protocols/replay.py bench "$NEW_OUTPUT/old-times.json" base
PYTHONPATH="$NEW_OUTPUT/second:$PWD" taskset -c 2 nice -n 15 "$PYTHON" -B protocols/replay.py bench "$NEW_OUTPUT/new-times.json"
```

The file `result/audit.json` gives per-query supports, failure reasons, scores and timing. `evidence/baseline*.json`, `evidence/first*.json` and `evidence/second*.json` retain all original reports and both orders. `evidence/v1/guard_effects.py` preserves the first module for exact replay. `protocols/default_cost.py` and `evidence/default_*.json` preserve the separate control timings. Only the supplementary module, independent ledger and tests, analysis scripts and their results are distributed in this local package.
