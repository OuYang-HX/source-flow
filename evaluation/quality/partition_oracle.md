# Finite Boolean partitions and integer actual arguments

## Registration

This exercise uses synthetic Java layout arithmetic only. Java text is
never run, imported or compiled. A hand-authored algebra defines straight-line
integer expressions, assignments, guards, local declarations, scopes, early
exits and ordinary arithmetic functions on copied parameters. One renderer
produces Java text with separate byte markers. Another traversal evaluates
the algebra over every primitive Boolean input vector. It never parses Java
and never imports the engine. Numerical operations retain the low 32 bits
with signed interpretation.

Each family has two constant settings. Each spelling contributes one complete
method selection and one expression selection. The first label contains all
reachable returns. The expression label uses only paths on which that
expression is evaluated. Each label includes a one-based line and half-open
UTF-8 byte offsets. Methods are declared in a plain class. The interpretation
assumes ordinary single-threaded completion, primitive arguments, no
reflective modification and the stated declarations. It does not infer an
input distribution or whether a real caller exists.

Expressions use the Java SE 21 rules for
[integer arithmetic](https://docs.oracle.com/javase/specs/jls/se21/html/jls-4.html#jls-4.2.2),
[left-to-right evaluation of arguments](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.7.4),
[overload selection](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.12.2),
[postfix updates](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.14.2),
[prefix updates](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.15.1)
and [assignment](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.26).
Applicable overloads in numerical exercises have a unique best signature.
Other exercises deliberately give an open or ambiguous setting. They ask
for abstention, without a numerical ground truth. These include incomplete
source sets and indeterminate values outside the finite model.

## Family split

The 14 strata cover repeated predicates, derived Boolean locals, mutations
of conditions, correlated integer locals, early returns, nested branches,
assignment expressions in arguments, unary updates, argument order, overload
selection, local scope and writeback, mixed control and calls, pressure and
unknowns. Each stratum has six hand-authored families. Each family has
four requests. A single fresh 32-byte random draw orders the families
independently within each stratum by SHA-256 of the draw, stratum and family
index. The first three go to development and the remainder to holdout.
The generator checks for repeated numerical source shapes across families
and for shared sources or families across the two sets.

| Portion | Families | Source strings | Queries | Numerical | Mandatory unknown |
| --- | ---: | ---: | ---: | ---: | ---: |
| Development | 42 | 84 | 168 | 156 | 12 |
| Holdout | 42 | 84 | 168 | 156 | 12 |
| Combined | 84 | 168 | 336 | 312 | 24 |

The 12 pressure requests in each portion retain their numerical labels even
when the engine runs out of work, evidence or representation budget. There
are 84 method and 84 expression requests per portion. Repeated observations
and variants within a family are correlated. This is a comparison of
specified finite exercises, with no population-level generalization.

Generate the split once, keep the draw, source generator, full registration
and holdout private until the candidate is fixed. Record digests before
any prediction. Release only development materials and aggregate denominators
during development. Do not regenerate or tune a draw in response to results.

## Observation and scoring

Run the two facts together through `Inspector.at`. Reuse the same inspector
only within an identical source snapshot. Preserve the first and repeated
answers. The observer opens the supplied questions and no labels. Use a
new process for reverse order and compare complete canonical response
ledgers, including scope, reasons and evidence. Timing excludes scoring.
Record exceptions without dropping a request. A changed answer on repeat
is marked unstable independently from the first-answer score.

Both fact pairs are accepted under an explicit `--facts` option. Only the
keys change. File, language, line, byte range and exact fact names must
match. A state answer is either one integer or an integer finite set. A
constraint answer has integer extrema. Use the following per-channel labels.

* `exact` means equality to the reachable set or its minimum and maximum.
* `wide` is proper overapproximation. A valid one-sided interval can be wide.
* `lost` omits a reachable value, even if it also adds unreachable values.
* `unknown` denotes explicit abstention for a numerical exercise. A
  complete constraint response without numerical bounds is `no-range`.
* `deferred` is the required abstention on an open exercise. A complete
  claim on such a control is `overclaim`.
* Exceptions, wrong coordinates, invalid shapes and uncleared incomplete
  claims have separate outcomes.

Joint exactness requires both exact answers. Joint deferral requires two
deferrals. Otherwise, a lost value or overclaim takes precedence over
incomplete and wide answers. The ledgers preserve both component outcomes.
Counts use the full assigned denominator. Keep pressure, scope and control
breakdowns with the totals. Compare errors separately from precision.
Uniformity of the first and reverse responses is a repeatability check.

## Reproduction after candidate freeze

Use a new directory for each experiment and one process at a time. The
original draw is required to reproduce the split. Generate it only for the
initial registration. Keep different version outputs separate. Use
`--reverse` with a new output file for the second run. No version digest
is encoded as a required candidate.

```sh
python -B -m unittest tests.test_partition_oracle
python -B -m evaluation.quality.partition_oracle freeze --root "$OUT" --draw "$DRAW"
python -B -m evaluation.quality.partition_oracle run --questions "$OUT/development/questions.json" --facts integer_state,integer_constraints --out "$OUT/old.json"
python -B -m evaluation.quality.partition_oracle run --questions "$OUT/development/questions.json" --facts partition_state,partition_constraints --out "$OUT/new.json"
python -B -m evaluation.quality.partition_oracle score --labels "$OUT/development/labels.json" --responses "$OUT/new.json" --out "$OUT/new-score.json"
```

## First comparison and release of the draw

The following record was appended after both engine snapshots were fixed.
The protocol above, generator, grader and tests were frozen before prediction.
The only released seed is the independent 32-byte family draw.

| Item | SHA-256 or source identity |
| --- | --- |
| Generator, observer and grader | `4b164dd869d08e4e07eb229b75a67036c961037c114c191293b2a918a77644f6` |
| Original protocol before this section | `cfd3b42f8ad291525620f6c89684f41e1e4ff0cdfd3684aca142f5d01aa7768d` |
| Grading tests | `0d4602093d43e61ff2b5c8cd1f1ef4e07ab3c3736a2ccb596fe50ad4e62a418d` |
| Draw commitment, using `digest(seed)` | `1d0396e4563579a8e0787993f842b7b31c526210a96edf44ea8210650a2025dc` |
| Development questions | `0565f390b2edfcb619dc05e8a47010400837516b2b9be8a5d8820e4b0e32da1b` |
| Development labels | `a7e4cb690d6330b7439d06e551d5fa7c6b1b49c1be02e010d4ccd1ed887e4e1c` |
| Holdout questions | `43c8e0dd04d7aa1d8c17d2868ce5fab6c751de0e433aba68b588293928fa098f` |
| Holdout labels | `a60121022737d6f3b0938617372bb0ebe4d8d655b4083ce8ff48f40226dde2a5` |
| Previous engine | `1b7f630421b380c75adb90bf5479c019b67be405299dbe5751c729703144f8a9` |
| Candidate engine | `891416c0da4a4f4f472b075a941159838776bed5d409a50f730457a8bc908a6b` |
| Candidate Git tree under `jstring` | `392c44e8bbad27b7954027af1f0cb548fa9a8f98` |

### Outcomes on the frozen denominator

Each line includes 156 numerical queries and 12 controls. Exact, wide and
unknown count numerical queries. Deferred and overclaim count controls.
There were no lost values, exceptions, malformed answers, mismatched
positions or unstable repeats. Earlier exact results remained exact.

| Portion | Version | Channel | Exact | Wide | Unknown | Deferred | Overclaim |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| Development | Previous | State | 12 | 60 | 84 | 12 | 0 |
| Development | Previous | Constraints | 23 | 53 | 80 | 8 | 4 |
| Development | Previous | Joint | 12 | 60 | 84 | 8 | 4 |
| Development | Candidate | State | 144 | 0 | 12 | 12 | 0 |
| Development | Candidate | Constraints | 144 | 4 | 8 | 4 | 8 |
| Development | Candidate | Joint | 144 | 0 | 12 | 4 | 8 |
| Holdout | Previous | State | 24 | 56 | 76 | 12 | 0 |
| Holdout | Previous | Constraints | 35 | 49 | 72 | 8 | 4 |
| Holdout | Previous | Joint | 24 | 56 | 76 | 8 | 4 |
| Holdout | Candidate | State | 144 | 0 | 12 | 12 | 0 |
| Holdout | Candidate | Constraints | 148 | 4 | 4 | 4 | 8 |
| Holdout | Candidate | Joint | 144 | 0 | 12 | 4 | 8 |

**Control regression.** Each portion retained four previous overclaims
(two expression and two method selections), retained four expression
deferrals and changed four method deferrals into overclaims. State still
deferred on all controls. Every overclaim came from a complete constraint
answer covering the full signed Java `int` range. The abstention rule
records a protocol failure even when the full type range is a sound bound
on normal completion. In particular, a free array element plus a fixed
integer can attain every `int` result. Incomplete or ambiguous declarations
do not establish an executable Java program.

| Portion | Control family | Previous overclaims | Candidate overclaims |
| --- | --- | ---: | ---: |
| Development | Array element | 4 | 4 |
| Development | Open interface call | 0 | 2 |
| Development | Ambiguous overload | 0 | 2 |
| Holdout | Conditionally missing callee | 4 | 4 |
| Holdout | Absent owner, one actual | 0 | 2 |
| Holdout | Absent owner, two actuals | 0 | 2 |

**Pressure and mixed cases.** In development, joint exactness was unchanged
at 0/12 for pressure and rose from 0/12 to 12/12 for mixed control and calls.
On holdout it stayed at 4/12 for pressure and rose from 0/12 to 8/12 for
mixed cases. Four remaining mixed selections used a conditional expression
with either a postfix increment or a prefix decrement in a call argument.
They yielded no finite state and only the full `int` constraint. Of the
other eight numerical holdout unknowns, four hit an expression limit and
four lacked a finite state despite exact bounds. All remain in the totals.

### Independent replay

The family split and its labels can be reproduced without loading an engine.
Use the released draw below. The printed split hashes should match the table.

```sh
set -eu
work=$(mktemp -d)
script=$PWD/evaluation/quality/partition_oracle.py
printf '%s\n' '{"seed":"d0eba4e031d53bf7ca70f6e6abca395a8bc764d8dd4c2a801eb4012698ff649b"}' > "$work/draw.json"
python -B -m unittest discover -s tests -p test_partition_oracle.py
python -B "$script" freeze --root "$work/panel" --draw "$work/draw.json"
```

For the engine comparison, set `OLD_SOURCE` and `NEW_SOURCE` to absolute
source roots containing the corresponding `jstring` directories. Use one
interpreter environment with the project dependencies. Run the frozen
script by path, so each process imports the engine from the specified root.
Verify the `engine` field against the table before comparing scores. Keep
the records even if any comparison differs.

```sh
for version in previous candidate
do
  if [ "$version" = previous ]; then
    export PYTHONPATH="$OLD_SOURCE"
    facts=integer_state,integer_constraints
  else
    export PYTHONPATH="$NEW_SOURCE"
    facts=partition_state,partition_constraints
  fi
  for part in development holdout
  do
    panel=$work/panel/$part
    out=$work/$version-$part
    mkdir "$out"
    for direction in forward reverse
    do
      flag=
      if [ "$direction" = reverse ]; then flag=--reverse; fi
      python -B "$script" run --questions "$panel/questions.json" --facts "$facts" $flag \
        --out "$out/$direction.json" > "$out/$direction-time.json"
      python -B "$script" score --labels "$panel/labels.json" --responses "$out/$direction.json" \
        --out "$out/$direction-score.json" > "$out/$direction-summary.json"
    done
    cmp "$out/forward.json" "$out/reverse.json"
    cmp "$out/forward-score.json" "$out/reverse-score.json"
    cat "$out/forward-summary.json"
  done
done
```

Forward and reverse ledgers were byte-identical for each comparison. The
preliminary development baseline included a duplicate forward invocation
identified by its direction flag. That duplicate was archived separately.
Every reverse invocation reported below was verified with `reverse=true`.
Elapsed time covers the 168 first queries only, excluding repeats and
scoring. These are single-core observations in separate processes.

| Portion | Version | First calls, forward / reverse (ms) | Score SHA-256 |
| --- | --- | ---: | --- |
| Development | Previous | 137.2 / 120.5 | `c17b35729ba99c100f82ad6ff5807a9a3dd231d269941b3edb2e82a99e36041e` |
| Development | Candidate | 189.9 / 187.3 | `978e8723c9ae30a41ea4d9a94ec8214b1654e140dff313be5423c851367ed78d` |
| Holdout | Previous | 101.3 / 102.9 | `dadced27709544520ead46e4acd141b38dec4924d35f5ae37edc63497a3a0165` |
| Holdout | Candidate | 151.9 / 142.3 | `a2e6e279c98869dd96d828a35ca0371af5b667316234c72941ef262af2888ccf` |
