# Folio drawing exercises

`cases()` returns 165 independent source snippets in deterministic order.
The record model covers Python, JavaScript, TypeScript, TSX and ArkTS.
The return model adds Java. Each language and model has six calibration
and six held-out regular families, plus one calibration and two held-out
protection families. All translations of a family stay in one split.

Each file stands alone. The entry is `paint`. The query selects the read
of `tone` in its final return using half-open UTF-8 byte offsets. Row k
uses bit j of k for parameter j, counting from zero. A null entry in an
output list means execution left before reaching that read. Classification
uses only reachable strings. Protection exercises reference intentionally
unresolved external values or effects and have a null output list.

The handwritten formulas and source templates share family identifiers.
No generated program is executed. The tests check dataset invariants and
serialization. Semantic review of the formulas remains a separate step.

`registration()` reports a count, joint strata and three SHA-256 digests.
`cases_sha256` covers all rows. `inputs_sha256` omits expected and outputs.
`labels_sha256` retains only id, expected and outputs. Each list preserves
generation order and uses compact JSON with sorted keys, unescaped Unicode,
one trailing LF and UTF-8 encoding.
