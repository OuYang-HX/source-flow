# Drawing toggles

Each record is an isolated syntax exercise. The target is the complete returned
expression or the single PostgreSQL projection. Offsets count UTF-8 bytes from
zero and exclude the end. The independent switches take only false and true.
For SQL, each row of the single table `drawing` supplies independent NOT NULL
boolean columns named by `inputs`. No filtering or aliases are involved.

`cases()` constructs fresh records in ID order. Each language contributes 21
calibration and 21 heldout records. Each split has three disjoint families of
seven records per language. Each family has two tautologies, two contradictions,
two varying expressions and one protection record. Reserve heldout for final
measurement. Keep labels, family and group out of analyzer inputs.

The oracle walks formula trees directly. It never executes generated text.
`rows` follows declaration order (SQL first occurrence), false before true,
last switch changing fastest. Protection snippets assume an externally supplied
pure boolean predicate `stencil(bool) -> bool` with unspecified behavior.
They require syntax only and may lack bindings for standalone compilation.
Their expected answer is unknown and their rows are null.

`registration()` reports count and two SHA-256 hex digests over ID-ordered
JSON arrays of objects. Input objects contain all fields except `expected`
and `rows`. Label objects contain `id`, `expected` and `rows`. Both use sorted
keys, compact separators, unescaped Unicode, UTF-8 and no trailing newline.
