# Drawing pointer setup

Each static classroom snippet declares a color and an uninitialized pointer.
Observe only the whole `emit(pad)` call. Neither the exercise nor its reference
calculation dereferences a pointer or executes the supplied drawing code.

Independently classify each of the two integer parameters as zero or nonzero.
Follow repeated and nested tests on the same four input rows, excluding rows
that return early. Both an address assignment and an explicit null pointer
assignment count as writes. Check hand counts of arrivals and unwritten
arrivals against the surviving rows. Require at least one ordinary arrival.
A single unwritten arrival is positive. An opaque assignment stays unresolved.

Check the selected byte range, comparison and both counts. Keep other matched
calls for review. Each split in each of C and C++ contains three positive,
three negative and one unresolved example, giving 28 observations across two
conditional CWE-824 cells. This exercise measures only the assignment
precondition. It cannot establish a dereference, a valid referent or any
runtime consequence.
