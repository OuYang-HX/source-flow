# Record component equality under an explicit contract

This source exercise concerns a caller-designated Java 21 comparison of two non-null
instances of one record. The caller requires equality over **every** component, for
all possible component values. Method names supply no evidence of this intent.
There is no compilation, invocation, target discovery or evaluation of Java source.

MITRE CWE 5.1 distinguishes [omitted required factors](https://cwe.mitre.org/data/definitions/1023.html)
from [using wrong factors](https://cwe.mitre.org/data/definitions/1025.html). We examine
two disjoint instances of these concepts. The first omits matching dimensions. The second
compares every dimension, pairing at least one with a different dimension.
[CWE-187](https://cwe.mitre.org/data/definitions/187.html) concerns portions of strings
and is outside this exercise. No application behavior or security impact is inferred.

## Registered domain and proof

Only one complete source file in the unnamed package is admitted. It contains one
top-level record and optionally a simple helper class. There is one static method with
two record parameters and a single return. Each comparison connects one component of
the first parameter to one of the second, in either operand order, with identical
primitive types from `byte short int long char boolean`. Each slot is used at most
once on each side. Disallow explicit accessors, constructors, additional members,
inheritance clauses, generic types, imports, annotations and arbitrary calls.

[JLS 8.10.1–8.10.4](https://docs.oracle.com/javase/specs/jls/se21/html/jls-8.html#jls-8.10.1)
specifies record components, private final fields, accessors and construction.
An implicit accessor returns the corresponding field. Direct field access is admitted
only inside its owning record. For these types the equality observed by `==` agrees
with the corresponding primitive component comparison in
[Record.equals](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/lang/Record.html#equals(java.lang.Object)).
Floating-point and reference components are excluded. Under these preconditions
each selected access is total and side-effect free in ordinary Java evaluation.
[Primitive equality](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.21)
and [Boolean conjunction](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.23)
give the same result with `&&` and [Boolean `&`](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.22.2).
The evidence records syntactic coverage. Short-circuit evaluation can skip later tests.

* `all-components` means the equality conditions are exactly the full diagonal.
* `missing-components` means a nonempty proper subset of that diagonal. Choose two
  records differing only on an omitted component to witness a false acceptance.
* `wrong-pairing` means a full nonidentity permutation. Give equal records a value
  on a moved component distinct from the values on all other components of that
  type. This forces a false rejection. Permuting those values in the second record
  to satisfy the tested equalities gives a false acceptance as well.
* Other shapes, including a partial nondiagonal mapping or a repeated endpoint,
  are unresolved. Some have counterexamples, but the contract test abstains from
  attributing them to just one cause. No partial proof is returned.

## Frozen validation design

The generator builds a graph before emitting source. For n = 2, 3, 4 integer
components it covers every nonempty partial injection. Summing
`C(n,k) × n!/(n−k)!` over k = 1 through n gives 6 + 33 + 208 = 247 graphs.
For each graph the independent oracle enumerates both records over two distinct
symbols per slot and checks whether the graph accepts unequal tuples or rejects
equal tuples. Two symbols suffice by the witnesses above. A false rejection on
a proper partial injection is deliberately held as mixed. An additional 24 full
diagonals rotate six primitive types across widths 2 to 5. Deterministic layouts
vary declaration names, term order, operand order, parentheses, conjunction,
method owner, access form and the byte positions following a multibyte comment.
Expected sites come from the emitter. The oracle uses no parser or engine.

| Frozen group | Queries | Required outcome |
| --- | ---: | --- |
| Proper diagonal | 22 | Missing component ordinals |
| Full nondiagonal permutation | 29 | Wrong term ordinals |
| Full diagonal, 3 integer and 24 mixed-type | 27 | All components |
| Partial with a wrong endpoint | 193 | Unknown |
| Contracts and selections | 11 + 6 | Unknown |
| Expression, record and signature boundaries | 22 + 18 + 11 | Unknown |
| Work budgets | 3 | Unknown |

The 342 distinct queries span 326 distinct sources. The 27 complete diagonal
controls are shared across the two comparisons and counted once. The 78 exact
answers require 78 record sites, 280 component sites, 156 parameter sites and
241 comparison sites with both selectors. The remaining 264 controls require
explicit unknown with a reason, empty assumptions and empty evidence.
No-node, parse rejection, exceptions, wrong status or indices, evidence mismatch,
unexpected determinations, invalid envelopes and abstentions on decidable queries
remain separate in the denominator. Missing or reordered rows invalidate a run.

The fixed JSON encoding is UTF-8, sorted keys, compact separators and one trailing LF.
Inputs contain source and query metadata only. The prediction step reads the
input file without loading labels. Seal answers before scoring and preserve the
first run, including all counterexamples. This is deterministic designed coverage
by one author, with no claims of an unseen external corpus or prevalence.

| SHA-256 | Artifact |
| --- | --- |
| `e2c1c06fdb8a3f18c7b7dbf111357419efd5ad70db70762d1b8662c407bb9c79` | Queries |
| `4b9a1577fa3945e113a0a1906bb8b97beaf758dcf925895b93bbd22d9cbde048` | Labels |

From the repository root with an unused output directory, run

```sh
mkdir trial
python -B -m evaluation.quality.record_comparison freeze --inputs trial/inputs.json --labels trial/labels.json
python -B -m evaluation.quality.record_comparison predict --inputs trial/inputs.json --predictions trial/answers.json
sha256sum trial/answers.json
python -B -m evaluation.quality.record_comparison score --labels trial/labels.json --predictions trial/answers.json --out trial/score.json
python -B -m unittest -q tests.test_record_comparison
```

## API and bounds

Pass the exact returned expression, including any outer parentheses, as `node`
and the owning method as the inspection unit. Bind `contract` to
`RecordContract(file, node, record_name_node, all_components=True, non_null=True)`.
The third argument is the name identifier of the record declaration in the
same syntax tree. Call `describe(flow, file, node, unit, contract=contract)` in
`jstring.record_comparison`. Omitting the contract yields unknown.

The result identifies components and parameters by one-based declaration order.
`missing` lists component ordinals and `wrongPairs` lists equality terms in
one-based source order. Each pair has its own extent. Its `first` and `second`
sites point to selector names in parameter order, regardless of operand order.
Positions contain the file key, one-based line and half-open UTF-8 offsets.
No identifier spellings, source excerpts or concrete component values are emitted.

The implementation checks the single parsed file up to 16 KiB, 4,096 tree nodes,
512 characters in the file key, simple ASCII names up to 63 bytes, 2 to 12 components
and expression depth 64. It rejects escaped source, ambiguous type resolution
and binding issues. A linear conjunction walk uses sets of endpoint ordinals
and emits at most 27 top-level evidence entries. The source, syntax and the
existing per-method lexical index bound the total work. Tuple enumeration is
confined to the independent teaching oracle.

## First sealed run

On Linux with Python 3.13.18, tree-sitter 0.25.2 and tree-sitter-java 0.23.5,
all 22 omissions, 29 full permutations with mismatches and 27 full diagonals
matched exactly, including both selector locations. Of 264 abstention controls,
263 returned a reasoned unknown. Query 210 is a deliberately unclosed record.
The evaluator rejected the file before selection, so this case remains
`unavailable / no-root`. It earns no abstention credit. There were no unexpected
determinations, exceptions, evidence mismatches or direction errors. No case,
label or scoring change followed the run.

Two fresh-process prediction passes over all 342 inputs took 138.630 and
148.657 ms with byte-identical answers. These times include import, per-source
inspection, prediction and the JSON validity check. In a separate measurement
on 271 graph queries, with parsed contexts and contracts prepared in advance,
the first traversal averaged 150.3 µs per call. The median of nine subsequent
full-pass per-call means was 73.6 µs with reused binding indexes. These are
local observations. Eight focused unit tests also passed.

| SHA-256 | Sealed artifact |
| --- | --- |
| `e078b9fdcf5a9c52cafb61dcf9d0a6dd0df39367ffb7780ac9bf0d524b3b68f3` | Generator and scorer |
| `e1dbb8b7c2e40bcfde1ab460e401b13dc0d1d1c70fb16937af7d2967c4d56730` | Analysis module |
| `11c7e169df88b53ca1a79b309ca74c5010b9c8d3d104afee1b5d19ace638c6d5` | First answers |
| `d7548be46f233548d04f2e41f523cf387d8f92c54f6aac6b98f2bcdeff9f8b08` | Scored rows |
