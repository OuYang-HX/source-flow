# Test262 numeric bitwise assertions

Source is the [TC39 Test262 expressions tree](https://github.com/tc39/test262/tree/3bdf15a6e251c469fea90cc613486b84272785a7/test/language/expressions)
at commit `3bdf15a6e251c469fea90cc613486b84272785a7`. See the
[upstream license](https://github.com/tc39/test262/blob/3bdf15a6e251c469fea90cc613486b84272785a7/LICENSE)
and individual file notices. No upstream scripts are bundled.

Pass the expressions directory to `load(Path(...))`, with original bytes for every
*.js under bitwise-and, bitwise-or, bitwise-xor, bitwise-not, left-shift,
right-shift and unsigned-right-shift. The manifest SHA-256 hashes UTF-8 lines
of lowercase file SHA-256, two spaces, relative POSIX path and LF sorted by path.
The label SHA-256 hashes the full cases array in path then source order using
compact Python JSON with sorted keys. Both constants are pinned in the loader.
Missing, extra or changed scripts in these directories fail the manifest check.
Parsing used tree-sitter 0.25.2 and tree-sitter-javascript 0.25.0. No JavaScript
is evaluated. Parse errors reject the input.

Candidates are immediate program-level if statements and direct assert.sameValue
call statements. Each contributes at most one case. Require strict inequality
with a single throw on mismatch and no else, or a two/three-argument sameValue.
Discard BigInt literals and BigInt identifiers in either operand, indirect
observations and actual expressions whose outer operator differs from the
directory. Labels come directly from the second operand as decimal integers
of up to ten digits with optional unary minus. Exclude negative zero, unary
plus, computed labels and nonnumeric labels. Operands of the observed operator
can involve coercions or bindings. The observation is specific to its script
context. Byte ranges are zero-based and half-open with outer parentheses removed.
Nested checks, exception tests and diagnostics supply no extra observations.

|Split|Scripts|Scripts with cases|Candidates|Cases|
|---|---:|---:|---:|---:|
|calibration|183|119|6194|5720|
|held|50|30|1424|1283|

The held group contains exactly paths whose UTF-8 SHA-256 as an unsigned
big-endian integer is divisible by five. All scripts remain in files, including
84 without cases. Exclusive exclusions in order are unsupported assertion
shape (12), BigInt (470), missing direct operator (115), unsupported label (18).
No sampling, per-script cap or model output enters extraction. Repetitive
shift tables dominate the cases and closely related files can cross the split.
Use per-operator and per-file coverage alongside case totals. This public split
cannot establish independence from prior training or broad language coverage.
