# Frozen JSON text questions

Use 50 hand-labelled pairs of drawing captions with two correlated alternatives
each. Use ten programming grammars and one PostgreSQL CASE grammar. In each split
and model there are two positions with a positive alternative, two positions
with neither alternative positive, and one mandatory abstention. Preserve
all 550 positions. Treat a missing or unmodelled alternative as an abstention.
The programming selector captures the single argument, the SQL selector takes
the whole CASE. Keep unmatched and extra sites visible. Report latency, bytes,
the full mask of agreeing rows, missed selections, wrong answers and guards.

* CWE-1286 concerns syntax under the [JSON grammar](https://www.rfc-editor.org/rfc/rfc8259.html).
* CWE-235 concerns a repeated decoded name within a single object.
* CWE-436 concerns two explicitly different policies (first and last assignment)
  disagreeing on the complete decoded value. Use typed value equality.
* CWE-1287 concerns a consumer expecting an object at the root.
* CWE-1289 concerns an ASCII case-insensitive palette resource identifier in
  the named string field equalling a supplied reserved name.

Only claim the stated input conditions. No claim about a product's response.
Only syntax can call an ill-formed document positive. All other questions
abstain on an invalid document. Keep older evidence for 235 and 1287 where
it already exists. Run `python -m evaluation.quality.ink_json_study --capture NEW`
and `python -m evaluation.quality.ink_json_sql_study --capture NEW_SQL`.

## Public syntax check

Use all `test_parsing` files from [JSONTestSuite](https://github.com/nst/JSONTestSuite/tree/1ef36fa01286573e846ac449e8683f8833c5b26a/test_parsing)
and the corresponding LICENSE. No upstream parsers, scripts or target code
are executed. Verify the license and content digest before reading the labels.
Run `python -m evaluation.quality.ink_json_public ROOT NEW.json`. Store only
digests, ordered label and result bits, counts and timings. No upstream bytes.

Per the [upstream classification](https://github.com/nst/JSONTestSuite/blob/1ef36fa01286573e846ac449e8683f8833c5b26a/README.md),
95 must be accepted and 188 rejected. Report 35 discretionary inputs separately.
The raw path uses strict UTF-8 and checks the decoded text. The source paths
wrap the same text as one ordinary literal in JS and Python and select a read
at the argument. These are three transports of one set. A is conforming, P is
malformed, U is unknown, E means the bytes cannot be transported as UTF-8
source, B denotes a transport over 64 KiB. Follow each vote with a bit for
retention. All unknowns remain in the denominator. Measure previously
unfiltered valid positions still kept and invalid positions lost. No extra
CWE or language credit for this test.
