# Swatch declaration fixtures

Run `python3 -B evaluation/quality/swatch_cases.py` from the public root to
write the registration. Verify with `python3 -B -m unittest discover -s tests -p test_swatch_cases.py`.
The generator only constructs strings. The tests check metadata and byte spans.

Each of eight arithmetic families covers three type visibility modes crossed
with three inheritance depths. The 72 ordinary labels follow a mathematical
position on a scale, with the first boolean changing fastest. Each assertion
is visited once. The 12 controls have null labels because the selected member
is mutable, inaccessible, instance-bound, initialized at runtime, or reached
with incomplete ancestry. Some controls deliberately lack valid Java bindings.

All offsets are half-open UTF-8 byte offsets. SHA-256 covers the generator
bytes, the ordered records without truth, and the ordered id/truth records
respectively. Both lists use compact UTF-8 JSON with sorted keys and raw Unicode.
