# SQLite storage contract transfer

Frozen question SHA-256 (canonical JSON with final LF)
`4df87027999abaeec4413cb00f7ba3fbb069f189879735d6ee5747847a216476`

The handwritten matrix specifies the input class and post-affinity logical class
for each of 24 literal spans. Each is assessed twice, once within the allowed
set and once outside. A completion must report the exact lowercase column, both
classes, comparison and the starts of both tokens in UTF-8 bytes. The range
includes quotes and excludes the following delimiter. Missing or incomplete
facts earn no credit on these 48 decisions.

Under [SQLite INSERT](https://www.sqlite.org/lang_insert.html) an explicit
column list binds by position. Under [SQLite datatype rules, section 3](https://www.sqlite.org/datatype3.html)
ordinary non-STRICT columns preserve NULL. BLOB affinity preserves the input.
TEXT converts integer values to text. NUMERIC and INTEGER convert small decimal
integer strings to integers. REAL converts those strings and integers to logical
real values. Alphabetic colors stay text. These exercises assume successful
writes without rowid aliases, triggers or rewriting. A comparison concerns the
supplied allowed set only. No database is used.

Report the five out-of-scope controls separately. Function calls, multiple
rows, bound parameters, duplicate targets and multiple statements require
absent/null storage facts or explicit incompleteness inside a facts object.
Exceptions and malformed envelopes fail. Each query gets a fresh inspector.
First, reverse and repeated passes must all agree on entire canonical responses
after restoring index order. Passing requires 48 correct and five guarded in
every pass. Inspect counts even when the all-or-nothing result is false.

From the project root with its package importable, call
`evaluation.quality.sql_contract_transfer.run(out)` with an empty directory
Path. Keep the bank, three indexed response files and summary together.
`verify(out)` checks the bank, order, canonical encoding, response hashes,
scores and stability against the saved summary without loading the inspector.
These checks detect accidental edits and do not authenticate a replacement
bundle. Archive the hashes separately.
