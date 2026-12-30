# Three independent decision ports

This is an addendum to [contract exercises](contract_exercises.md). It uses
the same strict reading of [670](https://cwe.mitre.org/data/definitions/670.html)
and the same grade and mechanism checks in `contract_judge`. It also reuses
`classroom_positions`, the byte-location and source identity helpers in
`contract_cases` and the direct call observation and file writer from
`contract_exercises`. It imports no earlier questions, answers or scores and
does not alter the original panel. Its new layout tables select the second
of two successive early returns. Different branches that produce the same
width are an ambiguity control. No code under review is executed.

The independently frozen manifest SHA-256 is
`9a8cc759ea0867afe0ef0ba0bf2ed3b8a329972ebd961e9457c8b4e91067b0e6`.
Each language has two positive, three negative and three abstention cases.
The denominator is 24 contracts on 18 texts with 198 required positions.
These are correlated ports. Each source is observed once per order.
C and JavaScript use the complete return statement including its semicolon.
Rust uses the complete return expression without the semicolon.
All ranges are half-open UTF-8 bytes with one-based lines.

The supplied domain contains exactly three immutable primitive Boolean
arguments in declaration order. The eight calls run through the full paper
table in binary order, with the first argument most significant. Each actual
argument, result, direct call and precise target must be supported. A unique
returned width identifies a leaf. The separate event observation must prove
the selected return's support count and give a matching visit witness on a
reachable path. The contract comparison only applies on a reachable leaf
with distinct result labels and a complete expected layout. Correct outputs
on at least one visit preclude an always-wrong conclusion for this path.
Wrong results at other terminals do not change it. The guard cases cover an
unreachable path, ambiguous output identity and incomplete external table.

- C23 uses `_Bool` parameters and the language's `true` and `false` keywords,
  without headers, macros, external preprocessing or alternate declarations.
- JavaScript must receive `booleanInputs: true` in the exact statement
  contract. The observer keeps any prior API shape rejection separately.
  The same call without that field is a mandatory abstention check. Complete
  explicit-domain conclusions must name the Boolean premise. None of these
  facts constrain calls with other types or mutable bindings.
- Rust uses plain top-level functions returning `i32`, literal operands and
  ordinary Boolean parameters. A checker limited to unit-returning functions
  must leave such paths unresolved.

The optional controls and every incomplete result remain visible. No weaker
call-only result can substitute for a missing event proof. Positive and
negative evidence in the same language with zero wrong proofs or overclaims
is required for a candidate pair. All conditional rows stay in review.

Use the existing environment and pinned ast-grep 0.51.4. These three
languages use the built-in grammars. Use fresh directories for each run.

```sh
python -B -m unittest discover -s tests -p test_decision_ports.py
python -B -m evaluation.quality.decision_ports freeze ports-fixed
python -B -m evaluation.quality.decision_ports run ports-observed
python -B -m evaluation.quality.decision_ports verify ports-observed
```

The replay stores raw forward and reverse answers, exact hits, scores and
separate timings. `verify` recomputes the grades from the retained streams.
Use the same manifest for subsequent revisions. This transfers a narrow
conditional classroom observation, without evaluating real systems.
