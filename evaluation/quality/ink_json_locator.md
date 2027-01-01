# Isolate the C call selection from the text solver

The [original study](ink_json_plan.md) used the historical positional
argument pattern for all ten languages. ast-grep 0.51.4 matched none of
the 50 C positions. It also matched none of the three unrelated calls
in `CONTROL` in [the replay](ink_json_fixed_study.py). A C statement
context with the same two metavariables and the same call_expression
selector recovered all three with their exact argument ranges.

Keep the [initial run](results/ink_json/checks.json), C misses included.
All 450 non-C positions are reused byte for byte. Only the C rule is changed.
The [selector-only run](results/ink_json_fixed/locator/checks.json) uses
the same engine. Preserve both runs independently from later solver
changes. To replay, run `python -m evaluation.quality.ink_json_fixed_study
--capture NEW`. Add `--reuse evaluation/quality/results/ink_json_fixed/locator`
to consume the corrected positions without rerunning a locator. Source data,
eligibility, split, labels, witness and score remain frozen.
