# Drawing classroom loop budgets

For nonnegative integer width n, count one unit every time any loop body is
entered. Each prefix of the nested indices contributes the number of valid
assignments to that prefix. Add all prefix counts, including outer entries
whose descendants are empty. Use exact integers and assign degree zero to
the zero polynomial. A budget is exceeded precisely when degree > maxDegree.

The preassigned bounds, degrees, budgets and short arguments are in SHAPES
and registration.json. Letters a through f index successive axes. A bound
x permits indices from zero through x−1, and +x includes x. The symbol n
denotes width. Every bound depends on at most one earlier axis, so independent
branches factor when counting assignments. Summing a polynomial over an
index from zero to a variable endpoint increases degree by at most one.
A fixed endpoint adds no degree. Thus every prefix has degree at most six.
Nonzero prefix counts have positive leading coefficients, so their highest
degrees cannot cancel. Eight evaluations suffice to verify the hand labels
by finite differences. Tests independently count each prefix as a forest.

From the project root, `evaluation.quality.drawing_degree.frozen()` returns
fresh records. The half-open UTF-8 byte interval [start,end) selects the
outer loop including its nested body and excluding the final newline.
registration() reproduces the manifest. Input rows exclude degree and totals.
Label rows contain id, degree and totals. Each array is hashed in frozen order
as compact UTF-8 JSON with sorted keys, unescaped Unicode and no trailing
newline. The generator digest covers the module bytes. Examples remain
inert text throughout.
