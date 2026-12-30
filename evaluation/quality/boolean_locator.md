# Drawing exercise expression ranges

Use `evaluation.quality.boolean_locator.scan(files, binary)` with the released
`evaluation.cwe.grammars` archive verifier, project Python dependencies and
ast-grep 0.51.4. Set CWE_GRAMMARS to the directory of pinned arkts.tgz and
sql.tgz. The opt-in integration test uses BOOLEAN_LOCATOR_LIVE=1 and AST_GREP
(the executable path). Run unittest discovery under tests.

Each result keeps the input key. The rule and kind identify an ast-grep
container confirmed by identical source bytes and Tree-sitter bounds
[anchor_start, anchor_end). The role identifies the derived [start, end)
in original UTF-8 bytes. Select every nonempty single return, the first if
condition per file (without mandatory parentheses), Rust function tail
expressions, and independent single projection and WHERE expressions of
simple one-table SELECTs. No type checking, truth classification or ranking.
An identifier or literal may also occupy a selected position. Unsupported
extensions, parse errors and missing anchors produce no candidates. Tool
and configuration failures propagate. Only numeric temporary source names
are scanned. Source is never executed or compiled.

These independent classroom rules leave #570 and #571 unchanged and make
no additional CWE detection claim. The lock covers scanner and rule bytes.
