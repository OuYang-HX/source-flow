# Register six conditional input questions before implementation

Use a whole `draw` call selected by the same kind-only ast-grep rule in
JavaScript, TypeScript, TSX, ArkTS and Python. The optional `value_schema` fact
asks if the value at positional index 0 disagrees with a caller-supplied
structural schema. Keep disagreement and uncertainty for human review.
Defer a match to the specification only on complete evidence.
No compilation, schema execution, external reference fetching or target execution.

Freeze the two decks, renderer, contracts, selector and scoring code in this commit.
Each of six questions has two positive, two negative and one mandatory abstention
in each of calibration and heldout. They share syntax renderings, so report
60 labelled cards and 300 locations. Fields are case-sensitive, an array's
item count differs from the number of fields. Separate omitted names from null
or empty values. Map the conditional questions only to the input situations
in CWE-229, 230, 233, 236, 239 and 241. No conclusion about handling, impact
or a real product. Preserve earlier facts for 236 in four syntaxes.
Use `python -m evaluation.quality.ink_shape_study --capture NEW` and the normal
offline grammars. Report all missed sites, wrong answers, uncertainty,
protection failures, review bytes and time. Count any other hits as retained.

## Independent public labels

Use the [JSON Schema Test Suite](https://github.com/json-schema-org/JSON-Schema-Test-Suite/tree/245a45abc90190c0bff04d97e6d2b541b4bb9f12/tests/draft2020-12)
at tag `Test-JSON-Schema-Acceptance-1.041`. Download the source zip by the
pinned commit ID, then run `python -m evaluation.quality.shape_public ARCHIVE NEW.json`.
The adapter verifies the upstream license and the content digest. It reads
all 46 direct JSON files (385 groups, 1,300 assertions, 763 valid and 537 invalid),
excluding optional subdirectories. No dependency on the upstream runners.
For each assertion preselect a synthetic call with a direct JS or Python
literal. This measures parsing, reasoning and queue retention, excluding
locator cost. Data is decoded from JSON, rendered by the adapter and never run.
These are two transports of the same labels, separate from CWE evidence.
No upstream sample texts in the result files.

Record the validity bits, votes and queue bits in upstream order within each
file. A means accepted by the schema, P means disagreement, U means unresolved,
E means the CLI cannot encode a schema number. Normalize integral doubles
to integers and count unsupported inputs as retained unknowns. No dropped
denominators. The baseline retains all positions. Report exact, wrong,
unknown by validity, dropped unknowns, retained valid and lost invalid.
Use [Core](https://json-schema.org/draft/2020-12/json-schema-core) and
[Validation](https://json-schema.org/draft/2020-12/draft-bhutton-json-schema-validation-01)
for semantics. Treat the suite as an external regression set. Do not tune
to examples or claim complete standards support.
