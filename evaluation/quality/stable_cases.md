# Stable local integer cases

From the public directory run `python3 -B -m unittest discover -s tests -p test_stable_cases.py`.
The test compares the full list returned by `fixtures()` to the JSON read by
`frozen()`. Running the module directly creates the registration only if absent.

The 88 independent classes comprise 60 core and 28 protection cases.
Each record identifies a file and source. The UTF-8 byte range [start,end)
selects the value expression of the first return. The method result type is
recorded in type. Each group describes one construction family.
Only the source, file, id and target range are needed as exercise inputs.

The Python model receives each original signed argument in ascending order,
with the last argument varying fastest. It never reads Java. Integer operations
wrap at 32 bits before widening. All long operations stay within signed 64-bit
limits. Only branch hits count, including hits returning zero.

Samples counts all input tuples, matched counts hits and distinct counts
different selected values. The digest is SHA-256 of the concatenated ASCII
lines `ordinal:value\n` for hits in enumeration order, using the one-based
ordinal in the complete input domain. Expected min and max are inclusive.
Expected values is sorted and complete through six distinct results, otherwise
null. Empty branches have null bounds and an empty list.
