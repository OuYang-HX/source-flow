# Tempera label exercises

Call `cases()` to obtain 144 independent source strings. Treat each file as
a separate unit. For the final return, classify the value read at the
half-open UTF-8 byte interval [start, end). Only paths reaching that read
count. One distinct string means fixed and two or more mean varies.

There are six renditions per family. Keep the family intact when splitting.
Per language, calibration contains six fixed, six varying and two protection
items. Heldout contains four fixed, four varying and two protection items.
Heldout uses different combinations of control flow, copying and composition.
Use only calibration for tuning.

Regular items have one to four primitive boolean parameters. Labels come
from hand-written finite formulas evaluated separately from rendering.
Index i sets parameter j (zero based, left to right) iff i & (1 << j)
is nonzero. A null entry denotes an earlier return. Protection items use
calls, indexing or loops outside the exercise grammar. Their entire output
table is null and the required classification is unknown, even if a richer
language model could infer the result.

All three hashes use the original row order and compact sorted-key JSON
with ensure_ascii=False, one trailing LF and UTF-8 encoding. Cases includes
every field. Inputs omits expected and outputs. Labels retains only id,
expected and outputs. Keep the formulas and labels separate from any
prediction input. The registration checks reproducibility and internal
consistency only. It does not validate compiler acceptance or run examples.

Run from the exercise root with
`python3 -B -m unittest discover -s tests -p test_tempera_cases.py`.
