# Explicit finite type partitions

An opt-in, direct fact for an isolated function whose only statement returns a Boolean expression of primitive type guards. It reuses the existing predicate signature, declaration and return checks, the lexical binding index, directional acceptance comparison and witness ordering. As of 0.30 its [public API](projections.md) is `view.assess(file, start, end, fact="type_partitions", contract={"axes": [["bool", "int", "str", "NoneType"]], "accepted": "0100"})`. The direct interface below uses tuples for the same axes. Existing rules and default queries stay unchanged.

## Interface

```python
from jstring import type_partitions

node = view.evaluator.exact_node(file, start, end)
unit = view._unit(node, view.evaluator.language_of(file))
contract = type_partitions.TypePartitionContract(
    file, node, (("bool", "int", "str", "NoneType"),), accepted="0100"
)
answer = type_partitions.describe(
    view._ensure_flow(), file, node, unit, contract=contract
)
```

Select the entire function declaration by exact UTF-8 byte span within the current snapshot. The contract uses the same file and node. Supply a tuple of one through four axes in formal order. Each axis is a nonempty tuple of distinct runtime type names in the intended order. The caller supplies the complete domain for this question. No other input kind, missing argument, caller or application policy is inferred.

The rightmost axis varies fastest. Character zero of each bit string denotes the first tuple. `trueBits` and `falseBits` partition the product, including all positions of unused axes. `parameters` records declaration locations and caller order. `probes` gives each atom's exact span, referenced axis indices, comparison mode and the reached, true and false bit strings. An unreached atom contributes neither a true nor a false bit. Witnesses are the first type tuples in their respective sets. Lines are one-based and byte ranges are zero-based and half-open.

The optional `accepted` string contains exactly one binary digit per type tuple. The existing `acceptance.compare` reports whether it matches the computed true set, counts extra and missing tuples separately and gives the first witness for each nonempty side. For the example axis above, Python `type(tone) is int` yields `0100`, whereas `isinstance(tone, int)` yields `1100` with an extra `bool` tuple. No acceptance comparison is made without the explicit bit string.

## Scope

| Language | Exact type-axis labels | Supported declarations |
|---|---|---|
| Python | bool, int, float, str, bytes, NoneType | Bare parameters or object annotations |
| JavaScript | number, string, boolean, null, undefined, bigint, symbol | Plain named parameters |
| TypeScript and TSX | Same primitive axes as JavaScript | Explicit unknown or compatible primitive atoms and unions |
| ArkTS | number, string, boolean, null, undefined | Compatible explicit primitive atoms and unions only |

Python permits built-in `type(p) is T` and `is not`, exact comparison against `type(q)` or `type(None)`, `isinstance(p, T)` including constant class tuples, and identity checks against None. The domain is exact built-in classes. Among these classes bool is an int for isinstance while class identity distinguishes them. Python built-ins must be unshadowed and standard. Arbitrary subclasses, replacement built-ins, metaclass hooks, numeric coercion and user protocols are excluded. See the Python language references for [isinstance](https://docs.python.org/3/library/functions.html#isinstance), [type](https://docs.python.org/3/library/functions.html#type) and [Boolean type](https://docs.python.org/3/library/stdtypes.html#boolean-type-bool).

The ECMAScript fragment permits strict comparisons of typeof with a recognized tag literal or another parameter's typeof, and strict identity against null or standard global undefined. Null is the only primitive in this domain with the object tag. No object, callback, boxed primitive, host exotic or global replacement is modeled. See [ECMAScript typeof](https://tc39.es/ecma262/multipage/ecmascript-language-expressions.html#sec-typeof-operator) and [logical operators](https://tc39.es/ecma262/multipage/ecmascript-language-expressions.html#sec-binary-logical-operators). The ArkTS premise is the stated compatible primitive source semantics. It does not assert acceptance by a particular compiler or behavior in other dialects.

Ordinary Boolean negation, conjunction and disjunction retain left-to-right short-circuit reach. All operands are statically validated, even when a particular term can never be visited. Inputs depending on values within a type, assignments, uncertain calls, unsupported annotations, default or variadic parameters, top-level declarations alongside the function, overloads, decorators, uncertain bindings and shadowing of relevant names are declined. An incomplete result includes reasons but no partial bit strings, witnesses, comparisons or probes.

The hard bounds are 16 KiB source, 1024 syntax nodes, 256 type tuples, 32 test atoms and Boolean expression depth 24. The default `max_work=8192` can be lowered. Charges cover method syntax, product construction, Boolean visits and individual reached atom evaluations. The supported predicates are constant on each type tuple under the stated premises. No example values are sampled. The module retains no cross-query result cache.

For a classroom exercise labeled #1287, these facts can support an explicit requirement about the accepted runtime types. For example, the caller can stipulate whether a Boolean counts as an integer. The fact cannot establish a real input boundary, general source validity, downstream use, a defect or a security impact. No catalog coverage credit is assigned.

## Independent frozen checks

The registration manifest digest is `09822489b658ee81db2a90324bce1b36b63e7a520d2f787661561d10a91dedf7`. The input and hand-answer ledger digest is `b7f6a06c11dc0b3f217980f3ecf48be33ddf8ca8e31fa843574bb2455e6c71a9`. The old finiterelease package digest is `b10871d74c2f2bbbff8b7cd5e51feb072be7590c61fa9adfd8848c23243eeb13`. The first and delivered standalone module digest is `af4e65e579ddf7b3b1ac2bd2631d3a07b8da0155a7df06760bf68007a6f87f3a`.

| Source language | Exact first answers | Controls declined | Cold median µs | Warm median µs |
|---|---:|---:|---:|---:|
| Python | 21/21 | 38/38 | 254.66 | 159.52 |
| JavaScript | 14/14 | 13/13 | 218.19 | 146.59 |
| TypeScript | 16/16 | 17/17 | 235.80 | 159.60 |
| TSX | 16/16 | 16/16 | 234.66 | 157.88 |
| ArkTS | 14/14 | 18/18 | 248.84 | 178.88 |
| Total | 81/81 | 102/102 | 238.76 | 159.85 |

The 183 decisions use 128 distinct inert source texts. They count separate selections and contract variations. The 81 modeled decisions cover 727 type tuples, with 266 true and 461 false rows and 108 anchored primitive probes. Seven of fifteen explicit acceptance sets match. The comparison tests include differences in both directions. The 70 extra tuples include 64 from the deliberately wide four-axis boundary. The six missing tuples are retained separately. These numbers describe hand-designed exercises.

The old public truth query was incomplete for all 81 modeled expressions. Declared truth returned two constant directions and 79 unknowns. Both older contracts answer different questions from the explicit partition. The integer `predicate_table` was not given invented integer codes to stand in for types. The complete old responses stayed unchanged. Forward and reverse responses agreed for all 183 decisions after excluding durations. Nine separate unit tests passed. No source example was compiled, imported or executed.

CPU time was sampled on one low-priority core with Python 3.13.5. The grammar versions are recorded in `result/audit.json`. Measurements exclude ordinary inspector construction. A foreign-snapshot rejection explicitly constructs another snapshot inside its test. The per-query median uses three first queries on fresh inspectors and seven warm repeats. Across modeled selections the nearest-rank p95 is 336.04 µs cold and 218.02 µs warm. Costs are descriptive and no default benchmark has been modified.

## Replay

Use absolute paths in the unpacked bundle and the matching Python environment with the existing language grammars. Supply a fresh private output directory. The checker copies the original Python package, verifies the registration and old sources, recomputes both arms in both orders and checks the focused tests.

```sh
taskset -c 2 nice -n 15 sh protocols/check.sh "$ORIGINAL" "$PYTHON" "$NEW_OUTPUT"
PYTHONPATH="$NEW_OUTPUT/optional:$PWD" taskset -c 2 nice -n 15 "$PYTHON" -B protocols/replay.py bench "$NEW_OUTPUT/repeat-times.json"
```

The archive includes the frozen ledger and scoring program, original and first raw responses, the independent regression tests, timing observations and an audit per query. The unmodified finiterelease package is a read-only external dependency.
