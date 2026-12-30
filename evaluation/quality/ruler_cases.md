# Paint width reference set

Call `evaluation.quality.ruler_cases.cases()` from the public directory. Each row
contains id, source, start and end (half-open UTF-8 bytes), storage (promoted
subtraction type), family, guard, inputs, reached and sorted distinct values.
Only the first five fields form the input. Counts cover all signed byte tuples.
Early exits contribute no target value. Guard rows retain exact references even
when a consumer reports only a bound or no decision.

The generator evaluates a finite plan with signed modular arithmetic, applying
Java integer promotion before arithmetic and narrowing at explicit casts.
The independent check reads restricted statement forms as data and uses fixed
width ctypes conversions. Neither path executes Java.

Run from public with `../../../src/.venv/bin/python -B -m unittest discover -s tests -p test_ruler_cases.py`.
Initial verification caught two out-of-range decimal literals. The offset sign
was corrected before freezing and the literal range check retained.

The registration records SHA-256 of generator bytes, the ordered input list
and the ordered complete rows. JSON uses sorted keys, compact separators,
UTF-8 without ASCII escaping or trailing newline. The test pins the registration
file digest separately.
