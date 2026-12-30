# Canvas traversal reference

Call `frozen()` to get fresh dictionaries in fixed language and design order.
Each file stands alone. A location is the half-open UTF-8 byte span from
the outer for keyword through the last byte of the loop, excluding its final LF.

Each language uses the same 24 regular designs and five protections.
The plan fixes the domain and budget before enumeration. A lower-case
letter or digit gives an exclusive bound. Capitals and suffixed plus signs
include the endpoint. Positions a through e denote successive counters.
The generator visits the innermost body once per legal tuple for each
integer from zero through nMax. An input exceeds the budget only when
its count is strictly greater than maximum. Protection counts are null.
Reverse iteration, non-unit stride, early exit, size mutation and branching
are outside this reference, including mutation with snapshot range semantics.

`registration()` hashes the module bytes and two ordered JSON arrays with
SHA-256. The source array omits counts. The label array contains id, counts
and maximum. JSON uses sorted keys, compact separators and literal UTF-8.
The committed registration format uses two-space indentation and one final LF.
Tests enumerate tuples independently from the design table. No generated
source is interpreted, compiled or passed to an analyzer.
