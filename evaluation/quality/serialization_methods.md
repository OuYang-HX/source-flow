# Java serialization method declarations

## Scope

This query examines five special method declaration forms on one ordinary
final class. The teaching classes have no fields, explicit constructor
or explicit superclass. The only direct interface is the standard
serialization marker. Their method bodies are empty or contain one inert
return. No execution, class loading, reflection, compilation or stream
handling occurs. These facts give no assurance about method behavior,
runtime use, data compatibility or correctness. They receive no CWE score.

The Java 21 [object serialization architecture](https://docs.oracle.com/en/java/javase/21/docs/specs/serialization/serial-arch.html)
separates default handling from method customization. In particular,
a replacement declaration and a class-specific field method address
different parts of that specification. The method shapes come from
[Serializable](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/io/Serializable.html)
and the [Serial annotation](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/io/Serial.html).

| Role in the response | Instance declaration form | When no declaration matches |
| --- | --- | --- |
| `write-fields` | Private void `writeObject`, one `java.io.ObjectOutputStream` parameter | Default field handling |
| `read-fields` | Private void `readObject`, one `java.io.ObjectInputStream` parameter | Default field handling |
| `read-without-data` | Private void `readObjectNoData`, no parameters | Absent |
| `write-substitute` | `writeReplace` returning exactly `java.lang.Object`, any access, no parameters | Absent |
| `read-substitute` | `readResolve` returning exactly `java.lang.Object`, any access, no parameters | Absent |

See [output §§2.3 and 2.5](https://docs.oracle.com/en/java/javase/21/docs/specs/serialization/output.html)
and [input §§3.4, 3.5 and 3.7](https://docs.oracle.com/en/java/javase/21/docs/specs/serialization/input.html).
The first two rows independently identify the default declaration paths.
A matching no-data declaration is only a shape fact. Its special
circumstances are not established by any selected final class. The last
two rows require the specified return type, even for a narrower declared
reference type. An annotation is recorded when present. It cannot make a
nonmatching declaration satisfy a role.

Use [JLS §8.4.2](https://docs.oracle.com/javase/specs/jls/se21/html/jls-8.html#jls-8.4.2)
for Java signature identity and
[§8.4.6](https://docs.oracle.com/javase/specs/jls/se21/html/jls-8.html#jls-8.4.6)
for declared exceptions. Access, static status and result type contribute
to serialization matching. They cannot distinguish duplicate Java method
signatures. Omitted or supported subsets of the standard declared
exceptions leave the method shape unchanged. Unmodeled exceptions cause
refusal. Ordinary array and variable-arity forms with the same element
type share a Java parameter type. See
[JLS §8.4.1](https://docs.oracle.com/javase/specs/jls/se21/html/jls-8.html#jls-8.4.1).

## Query contract

Call `describe(flow, file, node, unit)` at the exact class declaration
or its declared identifier, using the root Java program as the analysis
unit. After integration the public request is
`Inspector.at(file, start, end, facts="serialization_methods")`.
The selection, class name (`declaration`), interface type (`marker`),
method names (`site`), entire method declarations (`method`) and optional
marker annotations (`annotation`) use one-based lines and half-open UTF-8
byte offsets relative to the selected file. No source spelling, identifier
string, parameter value or file name is needed inside this fact.

A complete `serialization-methods` result has five `rows` in the table
order. Each row has a `role`, a `status` of `declared`, `default` or
`absent`, one `matched` position record or null, and all `nonmatching`
position records in source order. For each nonmatch list the structural
differences in the fixed order `static`, `access`, `result`, `parameters`.
No same-name method, only nonmatching declarations and a match alongside
other overloads remain distinct. The class status is `explicit` when any
of the five roles has a match and `default` otherwise. Inspect the two
field rows separately for their respective paths. A refused class gives
`unknown`, reasons, null class evidence and no partial rows.

The supported environment is a closed standalone Java 21 source with
standard library type identities, no external preprocessing and no
other class declarations. Accept fully qualified supported types,
explicit single-type imports and the ordinary implicit `java.lang`
types under these assumptions. See [JLS §7.5.1](https://docs.oracle.com/javase/specs/jls/se21/html/jls-7.html#jls-7.5.1).
A public type must agree with its file name. Unknown types, shadowing,
wildcards, additional interfaces, explicit inheritance, other members,
generics, conflicting signatures and nontrivial bodies are excluded.
This is a restricted source model with no whole-program type validation.
Budgets are 16 KiB, 4,096 syntax nodes, 16 imports, 32 methods and
eight parameters per declaration.

## Independent registration

The generator records each role and difference explicitly when composing
small geometry declarations. It computes positions from the generated
pieces with no parsing. Registration uses compact, sorted-key ASCII JSON
with a final LF. The 121 distinct queries comprise 37 classes with explicit
matches, 49 classes with no matching role and 35 guarded cases. The 430
confirmed role rows include 48 declared, 154 default-field and 228 absent
roles. Preserve all 57 nonmatching declarations and 22 annotation positions.
There are 47 rows that contain only nonmatching declarations of that name.

* Inputs `38a10ac684a35718c12dbea763a88894b11ce21f4157ec5734071907508e6a3e`
* Labels `8c73c4a7041472025eeb6b7ca840b45c4a06d8e25c2212e07f7d6e963cb844d9`

The prior public `syntax`, `symbols` and `serial_fields` queries are
preserved at the identical selection. Request `serial_fields` at the
declared class name as well, its supported selector. That query describes
default serial fields and accepts no methods. A separate comparison
reports presence of each reserved method spelling on the 430 confirmed
rows. A positive there simply means a same-name method exists. No score
treats an unsupported old API as a prediction.

The new query must match every role, source position, match, nonmatch
and reason category in the registration. Check both selection kinds,
preserve all restrictions and compare repeated and reversed responses.
Use fresh output paths each time.

```sh
python -B -m evaluation.quality.serialization_methods freeze ledger.json
python -B -m evaluation.quality.serialization_methods old old.json
python -B -m evaluation.quality.serialization_methods old old-reverse.json --reverse --verify old.json
python -B -m evaluation.quality.serialization_methods typed first.json
python -B -m evaluation.quality.serialization_methods typed reverse.json --reverse --verify first.json
python -B -m evaluation.quality.serialization_methods public public.json --verify first.json
python -B -m unittest discover -s tests -p test_serialization_methods.py
```

## First measurements

The previous queries exposed no matching method report on these 121
inputs. `serial_fields` completed on two registered selections and four
class-name selections. Checking only the method spelling produced 48
true positives, 335 true negatives, 47 false positives and zero false
negatives on the 430 registered roles. These figures describe the
separate spelling check.

The first direct method query matched all 37 explicit, 49 default and
35 unknown cases. All 430 role rows agreed, including the 48 matches
and 57 nonmatches. An independent pass over the recorded bytes checked
all 121 selections, both class and marker spans on the 86 supported
inputs, all 105 method names and enclosing spans, and all 22 annotation
positions. Repeating the query and reversing case order preserved the
complete responses. These measurements apply to this synthetic
declaration set. They do not estimate performance on arbitrary projects.

| Sorted output | SHA-256 |
| --- | --- |
| Registration | `86ea3cd85ff946e60c3e96d57eac21c5bf74432cac90618d750376edfbe4edb7` |
| Old queries and spelling check | `bce384c02473a344d58d28f2450380eca7259ee883095a3201afd06d49b07d35` |
| First direct query | `4f6d7751e5cf0707074d77a3e99ca48784bd49cbaced7da77470b781309a6b29` |

Each batch below used all 121 pre-parsed selections on one Linux CPU
with Python 3.13.5. For each case, prepare a fresh inspector, flow and
unit before timing two consecutive direct calls to `describe`. Measure
process CPU time per call and compare the complete answers. Sum by
batch, alternate query and case order, discard a warm-up batch and
report the median of five batches. Parsing, public dispatch and encoding
are outside the timed region.

| Fact and selection | First call, ms per batch | Repeat, ms per batch |
| --- | ---: | ---: |
| Fields at class name | 4.486 | 3.602 |
| Methods at class name | 13.250 | 11.484 |
| Methods at registered selection | 14.180 | 11.898 |
