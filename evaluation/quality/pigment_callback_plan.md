# Reachability from a selected callback registration

Freeze [trace labels](pigment_callback_cards.py), [source adapters](pigment_callback_sources.py)
and the [independent interpreter](pigment_callback_study.py) before the operation query.
Start at an explicit registration of a single named drawing callback. Ask whether
a supplied operation can be reached when that callback runs. Its sole numeric input
can be zero or nonzero. The registration channel does not restrict this input.
Each occurrence of the designated external operation is assumed non-reentrant for
this lesson. This is one conditional question for CWE-479. It says nothing about
actual delivery, timing, APIs, or whether overlap is possible.

Use 24 hand labels (12 per split), ten procedure grammars and every other
ordinary call hit in the denominator. Check both input rows, early returns and
the number and depth of reached operations in order. Keep unknowns and hits
outside the selected positions. Capture via
`python -m evaluation.quality.pigment_callback_study --capture NEW` on both systems.
