# Picks identity cases

Use Python 3.13 and the standard library. The generator treats all question text as inert data.
Each language contributes 36 regular cases and four protection cases. The oracle compares
allocation identities on both possible Boolean paths. Agreement on both paths means
`must`, disagreement on both means `distinct`, and mixed outcomes mean `may`.
Protection cases use null for unknown. The final result name occupies the half-open
UTF-8 byte interval [start, end).

`frozen()` returns fresh ordered records. `registration()` hashes two ordered arrays,
one containing every field except truth and the other containing id and truth.
Each digest uses SHA-256 over UTF-8 JSON with sorted keys, literal Unicode,
compact separators and no trailing newline.

Run from the checkout root with
`python3 -B -m unittest discover -s tests -p test_picks_cases.py`.
