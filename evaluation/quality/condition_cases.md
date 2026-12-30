# Drawing conditions

Import the generator as `from evaluation.quality import condition_cases as f`.
Each call to `f.frozen()` returns a fresh list of 42 scored items. Each call
to `f.fixtures()` returns a separate list of six demonstrations. Each pair
uses one Boolean statement tree and two renderers. Within either language,
seven scored items and one demonstration belong to each group.

Each record contains an opaque id, virtual file name, language, source, arity,
group, start, end and outcomes. The selected statement is
`source.encode("utf-8")[start:end]`, including the Java semicolon and
excluding indentation and the line break. Input row `bits` sets parameter
i in declaration order to the truth of `bits & (1 << i)`, counting from zero.

A recursive walker evaluates the original tree with a fresh local environment
for each input and mode. The walker stops at the selected assertion, so events
after it never change the observation. Disabled mode ignores all assertion
predicates. No generated source needs to be parsed, imported or run.

| Observation | Meaning |
| --- | --- |
| return | Explicit return before reaching the selected statement |
| bypass | Natural function exit without reaching it |
| prior | An earlier assertion fails |
| pass | The selected assertion succeeds |
| fail | The selected assertion fails |
| skip | Control reaches the disabled assertion |

The enabled outcomes determine the group. Any fail gives `fails`. Otherwise
any pass gives `safe`. All remaining cases are `unreachable`, including cases
that reach the position only in disabled mode.

Run from the public directory. The snapshot contains only scored records.

```sh
python3 -B evaluation/quality/condition_cases.py
python3 -B -m unittest discover -s tests -p test_condition_cases.py
sha256sum evaluation/quality/results/condition_cases/registration.json
```
