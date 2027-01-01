# Counted trailing arguments

Freeze [32 labelled drawing tasks](pen_tail_cards.py), [ten renderers](pen_tail_sources.py)
and [the grader and whole-call locators](pen_tail_study.py) before changing the solver.
Keep the two splits, all 320 positions, and any other hits. The observer assumes a plain
positional call with two fixed arguments. The second element requests a nonnegative
number of pairs and one final position. Only the number of written positions after the
fixed prefix is available. An extra unused position is allowed.

For each regular task, cross-check the two hand-labelled tests over all 16 assignments
of the two inputs using independent integer arithmetic. Mark the three negative-count
tasks separately from the 29 shortage and guard tasks. They must never increase the
CWE-234 denominator. This is conditional evidence about a supplied counted API. It
does not establish actual parameter consumption, ABI behaviour, or compiler acceptance.

Use `python -m evaluation.quality.pen_tail_study --capture NEW`. Require exact byte
ranges, projected count position, both tests and correct queue selection. Keep refusals
and misses, and report guards separately. Never execute or compile generated inputs.
Check a second OS against the same cases. Report review time separately from locating
and encoding. The comparison is against sending every located item to review.
