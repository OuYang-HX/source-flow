# Tint integer exercises

Import `cases()` from `evaluation.quality.tint_cases` at the repository root.
Each call returns fresh ordered dictionaries in a list. ASCII source spans
are half-open UTF-8 byte offsets over the full projection excluding the
terminator. There are 13 groups of 14 manually reasoned scalar exercises.
Ordinary labels use integers or Python None for SQL NULL. The 16 guard
items require abstention regardless of the placeholder None. They reference
unresolved names, depend on runtime state or project row values.

The reference is the SQLite [expression specification](https://sqlite.org/lang_expr.html)
and [core functions](https://sqlite.org/lang_corefunc.html) with three-argument
IIF support. Integer division truncates toward zero. Division by zero
produces NULL. Truth tests distinguish nonzero values from equality to one.
Unknown conditions skip a branch. Membership considers matches before
NULL propagation. Range checks combine inclusive comparisons with AND.
All ordinary numeric intermediates lie within [-4096,4096].
No SQL engine or system under test participates in production or checks.

Registration uses SHA-256 on raw generator bytes and two ordered JSON lists.
Inputs keep id, source, start and end. Labels keep id, guard, expected and
family. JSON uses sorted keys, compact separators and UTF-8 without a trailing
newline, including the registration file itself. Run
`python -B -m unittest discover -s public/tests -p test_tint_cases.py`
from the panel root to check structure and registration.
