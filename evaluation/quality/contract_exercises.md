# Three contract transfer exercises

These are post-implementation checks over small teaching texts, with the
questions, byte ranges, paper expectations and scoring fixed before the
first measurement. [CWE 5.1](https://cwe.mitre.org/data/downloads.html)
supplies the terminology. No exercise concerns a real product or estimates
a security finding rate. All source inputs are original and inert. The
protocol never imports, executes or builds them.

## Population

| Conditional observation | Positive | Negative | Guard | Total |
| --- | ---: | ---: | ---: | ---: |
| 474 platform behavior | 30 | 30 | 30 | 90 |
| 670 selected path | 14 | 21 | 21 | 56 |
| 1058 shared field | 5 | 5 | 4 | 14 |
| Total | 49 | 56 | 55 | 160 |

The SHA-256 of the sorted UTF-8 JSON manifest, with two-space indentation
and a final LF, is `57b9c4c46e5dea158958848b95a16ae05dd78eb8e5961894e100982d933f4f85`.
There are 250 source roles but only 134 distinct source texts. Each distinct
snapshot is queried once per direction. The same text can implement several
profiles or be judged under different stated obligations. Ports and repeated
roles are correlated. The observations represent 876 structural anchors,
including literal-bearing statements. Only the separate paper oracle supplies
expected values. It is never passed to the observer.

### Two platform implementations

[474](https://cwe.mitre.org/data/definitions/474.html) concerns differing
implementations of a function the caller actually uses. Slate-1 and Paper-2
are fictional classroom platform releases. Each supplies the implementation
in a separate source snapshot. The external manifest pairs precise same-role
declarations and their units. A platform tag alone carries no output or
availability information. Each implementation is present and directly called.

For each platform inspect all five ordinary calls on the complete miniature
domain 0 through 4. Check the selected expression, its direct call and
declaration evidence and each literal argument. Pair observations by the
measured input. Compare the returned integers for each input. The independent
tables include equal formulas, equal results only in the stated domain, a
single differing endpoint, and identical unordered output sets whose mappings
disagree. Reordering the probes must not change the comparison. Missing input
coverage, a unit mismatch or a different operation leaves no conclusion.
Presence across releases alone is the separate question in 589. No inference
is made about real operating systems, library availability, changes unknown
to a dependent caller, or other inputs.

The ten ports are Java, Python, JavaScript, TypeScript, TSX, ArkTS, Go, Rust,
C and C++. Only ordinary local calls and the displayed integer values are in
scope. No ambient macros, custom dispatch, modified bindings, preprocessing or
other participants are assumed.

### One path of a complete decision function

[670](https://cwe.mitre.org/data/definitions/670.html) requires a path that
disagrees with the intended algorithm whenever taken. This is a Class-level
interpretation subject to review. The examples compare a layout decision
table with a leaf in a nested tree. They do not test operator spelling,
switch syntax, exception handling, or event order.

Three immutable primitive Boolean parameters give eight rows in declaration
order, first parameter most significant. The contract independently supplies
the desired integer width on all rows. Inspect a call at every input, its
literal arguments, its actual callee and its result. All three leaf statements
and their returned integer literals are anchored. A unique leaf value links a
result to a single syntactic terminal in this tree. The selected complete
return statement is additionally queried with `guarded_events`. A single
event moves state 0 to 1 on that statement. Check the exact event, parameters,
support count and representative Boolean witness. The public event witnesses
alone need not list all assignments. The complete call table gives the
individual rows that the event count cross-checks.

Positive requires at least one traversal and disagreement on every traversal.
A mixed leaf is negative for this universal question even when some outputs
are wrong. Incorrect results on another path are also insufficient.
Unreachable leaves, repeated terminal values and incomplete contracts are
abstention controls. The independent witness audit retains an unreachable
case even if the solver declines it. No sampled input extrapolation is used.

The decision tables use seven ports in Java, Python, Go, C++, TypeScript, TSX
and ArkTS. Inputs satisfy the shown Boolean annotations. No reliance on
a Python hint or TypeScript type as a runtime guarantee is implied. C boolean
spelling and preprocessing, untyped JavaScript parameters and Rust return
expression shape are outside this shared statement protocol. No score is
assigned to those combinations.

### Two entries to one teaching method

[1058](https://cwe.mitre.org/data/definitions/1058.html) needs a multithreaded
context and a non-final static element whose use fails a required property.
The supplied model stipulates two independent callers reaching one Java
method, a freshly initialized shared field, no surrounding serialization,
no other actions, and observation **only of the final field value**. Both
invocations use the very same straight-line compound update. A read obtains
the current field value, followed later by a write of the computed result.
This defines an explicit sequentially consistent classroom schedule model.
The field must be a volatile static non-final int. Volatile does not establish
that a compound operation is one indivisible update in this model.

The public class-state fact must bind the exact field and local reference or
qualified access. A shadowing local can leave the observed field unchanged.
The selected assignment has its operator and operand positions taken from
the public exact AST node. Public literal values supply the constant initializer
and right operand. Simple well-formed operations stay within small nonnegative
int bounds. The scorer independently enumerates all six orders preserving
each lane's own read before write. Each final value is checked against two
hand-computed values for serial and overlapping schedules. A deviation
requires a permitted final value different from the serial result.
Examples include idempotent bit combinations, a fixed point, toggling,
qualified access and a local hiding the field. A negative is limited to the
specified final-value comparison. It makes no claim about intermediate
values, races, schedulers, all JVM executions, or other callers. Missing
entry or observer requirements, ordinary non-volatile fields and synchronized
methods remain unknown.

The six schedules are an explicit evaluation-side mathematical comparison.
The source engine supplies bindings, syntax and scalar evidence. Its
independent event-token interleaving API does not infer shared-field
read-modify-write effects. This exercise adds no automatic concurrency rule.

## Boundaries and scoring

- `classroom_positions` supplies the existing generic ast-grep 0.51.4 transport
  and its accounting. This panel supplies new selectors, texts, anchors,
  label tables and comparisons. No other exercise labels are read. A missing
  required location suppresses the delivered answer without hiding its direct
  observation. Extra candidates remain unlabelled. Locations use UTF-8
  half-open byte offsets and one-based line numbers.
- `Inspector.at`, `Inspector.assess` and `Evaluator.exact_node` observe only
  frozen snapshots. The observer receives no judgments. The scorer checks
  every literal and endpoint against separate expected positions. Incorrect
  definite evidence, incomplete answers, absent anchor transport and controls
  are retained separately. A candidate language pair requires verified
  answers in both directions and no incorrect assertion or overclaim.
  Unknowns remain in the original denominators. Every result is conditional
  and the entire review queue is retained, including all negatives.
- [1073](https://cwe.mitre.org/data/definitions/1073.html) and
  [1060](https://cwe.mitre.org/data/definitions/1060.html) have no credited
  sample. Direct site counts already represent a different contract, 1084.
  They cannot independently establish the client or server role, which
  calls actually become database queries, the same workload on an efficient
  alternative, or availability and use of that alternative. Specifying all
  of these as precomputed truths would answer the question by construction.
  The catalog also marks both as prohibited for vulnerability mapping.

## Reproduction

Use the existing analysis environment. Set `AST_GREP` to the pinned binary
and `CWE_GRAMMARS` to the existing offline grammar directory. Choose new
directories for each freeze or run.

```sh
python -B -m evaluation.quality.contract_exercises freeze contract-panel
python -B -m unittest discover -s tests -p test_contract_exercises.py
python -B -m evaluation.quality.contract_exercises run contract-results
python -B -m evaluation.quality.contract_exercises verify contract-results
```

`run()` returns the first answers, hits, grades and engine digest without clock
data. The CLI separately stores timings and both orders. `verify` scores the
saved streams again without querying a candidate. Compare the same manifest
on later engine revisions. Preserve the original answer and timing files.
