# Binding projection references in ordinary PostgreSQL SELECT lists

The selected source range is an entire, standalone decimal position or
unqualified name in `ORDER BY` or `GROUP BY`. It excludes ordering
direction and null placement. The answer identifies **one projection
term of that same SELECT**, including any alias but excluding neighboring
commas and whitespace. File positions are one-based lines and half-open
UTF-8 byte ranges. This is a source binding under PostgreSQL 18 semantics.
No database, catalog, execution, plan, or assumed table layout is involved.

## Exact byte queries when the grammar rejects a statement

Use `Inspector.at` or `Inspector.at_many` with `facts="sql_projection"`.
For a failed SQL parse, a [private parser view](../../jstring/sql_fragments.py)
can supply a missing optional FROM context, an implicit ASC before
NULLS FIRST/LAST, and an unambiguous equal-width encoding of doubled
quotes inside identifiers. No marker may occur in the input. Each edit
must occupy the expected grammar role. The adapted tree must parse in
full. Both the selected token and the projection term must round-trip to
the exact input bytes. No synthetic table is available as evidence.
Without an explicit FROM, table-dependent terms remain unresolved.

The base snapshot keeps its parse error and has no usable root. Other
facts and line/column queries retain their ordinary failure behavior.
Only the first 16 eligible failed SQL files in lexical filename order
are retained, at most 32 KiB each. There are at most four cached views,
4096 tokens, 16 insertions, 64 encoded identifiers and 48 grouping levels
per view. Nested comments, uncertain quoting, other syntax errors and
budget exhaustion can all prevent a result. The [regression tests](../../tests/test_sql_fragments.py)
cover updates, mixed queries, mutation isolation and multi-byte evidence.

## Independent development checks

The self-written drawing and layout fragments in
`tests/test_sql_projection.py` mark each query with `@...@`. For a
positive case, `[[...]]` marks the entire expected term independently
of the grammar's field names. Markers are removed before parsing.
The development set contains 25 bindings and 40 deliberately unresolved
queries. The complete cases require the clause, lookup route, one-based
position, site and term coordinates. The controls require a reason, the
selected coordinates and no usable projection or ordinal. A separate
test checks snapshot identity, detached results and omission of raw names
and values. These are local regression checks. They do not measure
generalization or estimate a production error rate.

The harness runs only the Python inspector and unit tests. Never submit
the strings to an SQL execution engine. Keep the first responses even
when a check fails. Freeze these checks and the baseline package before
adding the module. Reproduce in a checkout with the project's dependencies.

```sh
python -B -m unittest -v tests.test_sql_projection
```

## Rules and sources

* PostgreSQL 18 [SELECT, GROUP BY and ORDER BY](https://www.postgresql.org/docs/18/sql-select.html)
  defines one-based positions and opposite name precedence. A standalone
  ordering name prefers an output. A grouping name prefers an input
  column. A name resolving to an input cannot certify a projection alias.
* [Sorting rows](https://www.postgresql.org/docs/18/queries-order.html)
  describes the standalone-name requirement. A name inside a larger
  expression or a qualified reference does not supply this proof.
* [Select lists](https://www.postgresql.org/docs/18/queries-select-lists.html)
  explains output labels, including inherited labels of simple columns.
  `via="alias"` means lookup by output name, including these inherited
  labels. Two matching outputs supply no unique term location.
  Wildcard expansion prevents a fixed projection map.
* [Lexical structure](https://www.postgresql.org/docs/18/sql-syntax-lexical.html)
  and [Appendix C](https://www.postgresql.org/docs/18/sql-keywords-appendix.html)
  guide identifier folding, quoting, the default 63-byte name limit and
  keyword exclusions. Double-quoted names keep their spelling.
* [Table expressions](https://www.postgresql.org/docs/18/queries-table-expressions.html)
  and [VALUES](https://www.postgresql.org/docs/18/queries-values.html)
  describe derived tables, exposed column names and renaming. A base
  table's alias list can rename just a prefix. It cannot close an
  unknown schema. Without a known complete input list, name-only
  grouping references stay unresolved.

## Query and limits

Call `jstring.sql_projection.describe(flow, file, node, unit)` on the
exact selected node in the current SQL syntax tree. The envelope has
`kind="sql-projection"`, `complete`, `reasons`, `line` and `byteOffset`.
A successful answer includes `clause` (`group` or `order`), `via`
(`ordinal` or `alias`), the one-based `ordinal` and `projection` with
`file`, `line` and `byteOffset`. An incomplete answer clears all target
fields. The selected name, expression and literal text are never returned.

Only a direct grouping element or the leading expression of an ordering
item can qualify. Walk from that item through its own `from` to a direct
`select` in a statement or subquery. The list's immediate `term` children
provide ordered positions. This excludes neighboring statements, function
arguments, window sort keys and sibling queries. A simple field contributes
its last identifier unless renamed. The model also accepts constants,
simple arithmetic and a restricted single-argument invocation shape.
An invocation with a star argument still supplies one output. A projection
star may expand to many. The latter causes abstention.

Literal positions accept ASCII decimal digits, including leading zeros.
No signs, casts, fractional syntax or parameter evaluation are used.
Tokens must be separate even when the multi-dialect grammar accepts
adjacent words. The parser sometimes represents a quoted name as a
literal. Interpret a complete double-quoted token as an identifier in
PostgreSQL. Fold only ASCII unquoted names and conservatively exclude
the same ambiguous keyword set as the declaration query.

For grouping names, use only directly visible, closed input labels from
simple derived tables, local ordinary common table expressions or literal
`VALUES` rows. Apply explicit column renamings before checking collisions.
A match on any input rules out an alias proof. An unresolved schema,
projection expansion, generated label needed for lookup, unsupported
relation, set operation, aggregate-like grouping target or non-unique
output yields an incomplete answer. Source validity, input field existence,
type checking, aggregate legality, and the contents of relations are
outside this query. For example, knowing where a name binds in a list
cannot prove that its expression is valid against a deployed table.

The source budget is 32 KiB, 4,096 syntax nodes and depth 64. Each
checked list allows up to 128 items and the local FROM up to 32 relations.
There is one bounded syntax and token pass, followed by direct list checks.
Only relevant output lists are inspected for labels. There is no recursive
catalog or cross-file search. For a fixed relation cap, the work is linear
in source bytes and syntax size. Temporary storage is bounded by the same
syntax and list limits.

The installed multi-dialect grammar has coverage gaps. In development,
`ORDER BY` without `FROM` and some `NULLS LAST` forms lacking an explicit
direction produced no exact node. Such inputs stop at parsing. No text
rewrite, implicit schema or fallback search is used to force a binding.

## Development observations

The initial package fingerprint was
`124389fa5947de09d28e18d64ddf0f71c45309b82e75eb82e7b99c6d05e4afa3`.
Checks were registered before the module. SHA-256 of the test file was
`bd783b16b22f2b2d4c49c70fdac0ecd54b0c29a65d8fdacdef2156051f37c54e`.
The first module fingerprint was
`3cf5f855518a348812221c67027f60e9827c2c73604bec7ed88f2c905ab12982`.
All 25 expected bindings and 40 incomplete controls agreed on the first
run. Two runs with fresh inspectors had identical answers. The response
digest was `a14a8409d098fd5ddd6fc05f4f7036e8eb13628cb7d804ac93ac34ec57a49cd9`.
To reproduce that digest, serialize the list of answers in `_BOUND` then
`_UNBOUND` order with Python `json.dumps`, sorted keys, ASCII escapes,
compact comma and colon separators, and a single final line feed.

A separate check used the six spellings `cell`, `Cell`, `"Cell"`,
`"cell"`, `row_id`, `"row_id"` for each of two output aliases, one
requested name and one derived input label. The reference grouped these
spellings into three identities before forming the Cartesian product.
Both clauses were tested. Of 2,592 combinations, 576 ordering and 340
grouping queries bound to one term. The remaining 1,676 stayed unresolved.
All outcomes agreed with the name and precedence table. Reusing the same
few names and statement shapes makes these correlated regression checks.

On one Linux process, 65 initial calls took 3.60 ms total after parsing.
For an additional list of 128 integer constants with separate output
aliases, looking up the last name on a reused syntax tree took a median
of 0.90 ms over 51 direct calls. The 95th percentile was 1.31 ms. With
129 projections the query returned an incomplete answer. These local
timings exclude parsing and are descriptive only.
