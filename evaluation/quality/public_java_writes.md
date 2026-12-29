# PMD Java local writes, controlled external comparison

## Registered scope

The question is whether public source facts agree with a narrowly selected
set of PMD rule expectations on small, self-contained teaching methods. The
exercise makes no claims about other Java programs. It produces no code changes,
deletion recommendations or automatic review decisions.

The upstream is [PMD 7.19.0](https://github.com/pmd/pmd/releases/tag/pmd_releases%2F7.19.0)
at `2373452e01460c91bc575220e1b22941bbb75a49`. Keep the complete
[UnusedAssignment.xml](https://github.com/pmd/pmd/blob/2373452e01460c91bc575220e1b22941bbb75a49/pmd-java/src/test/resources/net/sourceforge/pmd/lang/java/rule/bestpractices/xml/UnusedAssignment.xml)
and [LICENSE](https://github.com/pmd/pmd/blob/2373452e01460c91bc575220e1b22941bbb75a49/LICENSE)
in a private input directory. PMD uses a BSD-style license with an additional
acknowledgment provision. Neither the fixture nor its source-bearing manifest
is distributed here. The protocol verifies both hashes before parsing XML.
No PMD, compiler, test runner from upstream, downloaded module or example
program is invoked. Only the local Python protocol and existing parser and
inspection dependencies are used.

The [official rule](https://docs.pmd-code.org/pmd-doc-7.19.0/pmd_rules_java_bestpractices.html#unusedassignment)
checks assignments for unused values. It has separate options for reporting
variables that are never read at all and certain increment expressions.
[Official tests](https://docs.pmd-code.org/pmd-doc-7.19.0/pmd_userdocs_extending_testing.html)
give one expected report count per case and optional line numbers and messages.
A zero is an explicit case expectation under that configuration. It cannot
establish that every write must be read. A positive count also cannot establish
which individual writes are unused when the location is absent or ambiguous.

## Selection and independence

All 169 test ordinals, options, expected counts and supplied line numbers are
recorded in source order. XML comments are retained for provenance checks.
Only active elements of the correct XML name count toward the labels. Counting
children indiscriminately also counts disabled historical messages. A synthetic
regression test checks that distinction. [PMD's test parser](https://github.com/pmd/pmd/blob/2373452e01460c91bc575220e1b22941bbb75a49/pmd-test-schema/src/main/java/net/sourceforge/pmd/test/schema/BaseTestParserImpl.java#L204-L226)
trims outer blank lines first, then common indentation. Byte coordinates refer
to the corresponding normalized snippet, with one-based lines.

The gates run before asking any source fact. A case is rejected on the first
applicable boundary. Metadata, nearby XML comments and spelling are checked for
issue links, reported regressions, project references or sensitive contexts.
We also reject source-version overrides and suppression cases. The lexical
gate permits ASCII snippets of at most 2,048 bytes and 48 lines. It excludes
qualified access, string quotes, annotations, imports, external construction,
inheritance and exception contexts. The grammar gate permits one ordinary
method in a single class, primitive integral or Boolean locals and parameters,
plain expressions, conditionals, loops and simple switches. It excludes calls,
fields, arrays, captured scopes, unknown names, repeated binding names and
complex write targets. This screening checks the self-contained syntax of an
exercise. It does not establish Java compilation or control-flow feasibility.

| First disposition | Cases |
| --- | ---: |
| Disabled upstream | 1 |
| Provenance or context | 39 |
| Version or suppression | 2 |
| Nonlocal or complex source spelling | 80 |
| Outside local grammar | 35 |
| Other than one ordinary method | 1 |
| Admitted | 11 |

Among the 168 active tests, 86 have positive counts and 82 expect zero. Of
135 active diagnostics, 119 have line numbers in 74 cases. **Only 11 cases**
meet the classroom restriction. Eight expect reports and three expect zero,
with nine expected reports and five supplied lines. There are 14 case/write
combinations, three cases without an explicit write, nine distinct neutral
inputs and twelve distinct input/write combinations. This small, selective
sample cannot estimate general accuracy or the frequency of dead writes.

An independent syntax walk selects the exact name of every initialized local
declarator, direct assignment target and updated variable. Implicit writes on
parameter entry and declarations without initializers are outside the selector.
Java comments are replaced with spaces byte for byte except for newlines.
The named syntax and extents must agree after this replacement. Equal neutral
inputs share one prediction, including where PMD options change. The observation
stage receives source, positions, write forms and a content key. It receives
no XML, expected counts, lines, descriptions, options or ordinal labels.

## Scoring and cost

For each distinct neutral input create a fresh `Inspector` separately for
`obligations`, `uses` and `use_paths`. Call `Inspector.at` at each selected
identifier in source order, then repeat on the same instance. Preserve the
first and repeated answers. A changed answer, malformed response, wrong
definition anchor or exception is an error. The reported direction concerns
the value after a completed local write. Any read of that value suffices for
a first read even if the value is subsequently discarded.

* A complete `never` supplies a signal. Any such signal in an error-free case
  gives `report`. All selected writes must be complete `must` to give
  `all-must`. A `may`, mixed read and stop evidence, or insufficient evidence
  otherwise gives `unresolved`. A case without a target gives `no-write`.
  Errors take priority. The positive and zero-report denominators are separate.
* Relative to PMD's expectations, `report` in the positive and zero groups
  supplies the case-level true and false positives. `all-must` supplies a
  negative prediction. Unresolved and unselected cases stay visible. They
  earn no negative credit. PMD configuration differences are recorded and
  no analyzer output is filtered to imitate them.
* A supplied line has a unique comparison only for exactly one diagnostic
  and one write on the line. Ambiguous and empty lines remain separate.
  Expected reports without line numbers stay unlocated. Additional lines
  carrying a signal are recorded only where all expected lines are known.
  An additional line on a positive case has no independent negative label.
  Even a matched line gives no independent column or first-read evidence.
* Freeze the inputs, labels, protocol and scorer before prediction. Seal
  answers before scoring. Keep the first result and all disagreements.
  Reversing the fact order in a fresh process must preserve the answer file.
  Timings separately measure inspector construction, first queries and repeats.
  Serialized size sums the first compact JSON rows, including span and final LF.

| SHA-256 | Frozen artifact |
| --- | --- |
| `15933f0ca3865c966598b3a6425b2e1181ed54b0bf5ee2c160d13dda34041b36` | XML |
| `296dae48eae5658f449a89cf512b8e05386c9c5adfb23d74cfb24efa145625db` | License |
| `3b24fa315e542955f8df58f33872e5a77fbd041adbd67e60ac75c6e4ee877999` | Neutral inputs |
| `0dfe3f0e66bee7224101861ad4b3ccbcd63811e85d2f52dabf2c86135f66989c` | Labels and exclusions |
| `09461f9463fae0bd06a478de9383516cc647934705d1ef8e91a3bcb405502d58` | Selection and scoring script |
| `cbb96f6c1448ea61af6ec2ad942f0f78c87ce5c91b613538a0f19a93dd72bdb0` | Baseline engine |

Use a fresh private directory and the fixed engine copy. Supply the directory
holding `UnusedAssignment.xml` and `LICENSE` as `$PMD_FIXTURES`.

```sh
mkdir trial
python -B -m evaluation.quality.public_java_writes freeze --fixtures "$PMD_FIXTURES" --inputs trial/inputs.json --labels trial/labels.json
python -B -m evaluation.quality.public_java_writes predict --inputs trial/inputs.json --predictions trial/answers.json
sha256sum trial/answers.json
python -B -m evaluation.quality.public_java_writes score --labels trial/labels.json --predictions trial/answers.json --out trial/score.json
python -B -m evaluation.quality.public_java_writes predict --reverse --inputs trial/inputs.json --predictions trial/replay.json
cmp trial/answers.json trial/replay.json
python -B -m unittest -q tests.test_quality_public_java_writes
```

For a new comparison pass the same explicit `--engine` digest to both
`predict` and `score`. The digest covers names and LF-normalized module
sources. Each new run must retain its own answer and score files.

## Sealed observations

The public facts agreed on which five positive cases and which one zero-report
case had a `never` signal. The following counts are **relative to the upstream
rule configuration**. A row's six outcome columns sum to all eleven admitted
cases. No case was assigned a negative prediction merely because a query was
missing or unresolved.

| Fact | Positive, report | Positive, all must | Positive, unresolved | Positive, no write | Zero, report | Zero, no write |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `obligations` | 5 | 2 | 0 | 1 | 1 | 2 |
| `uses` | 5 | 0 | 2 | 1 | 1 | 2 |
| `use_paths` | 5 | 0 | 2 | 1 | 1 | 2 |

None of the three zero-report cases had an all-must answer. At the distinct
write level, `obligations` gave 7 `must` and 5 `never` answers. The other
two facts each gave 6 `must`, 5 `never` and 1 `unknown`. No invalid answers,
wrong anchors, exceptions or unstable replies were observed. A structural
cross-check found a single `if` in each of cases 3 and 6. Only case 3 has
explicit writes. No loops passed the gates. These data cannot test path
sensitivity across a range of branches or loops.

| PMD ordinal | Observation |
| --- | --- |
| 3, 50, 89, 91 | One uniquely paired diagnostic line each, all four received `never` from all three facts |
| 4, 5 | Identical neutral input, one `never` in each. Case 4 expects zero, case 5 enables `reportUnusedVariables` and expects one report with no supplied line |
| 6, 129 | Zero expected and no selected write |
| 126, 127 | Same neutral input. The expected initial parameter value precedes the selected reassignment. Case 126 marks a line with no selected write. Case 127 supplies no line. `obligations` reports a read of the reassigned value, while the Java-specific facts abstain on this binding |
| 128 | Two expected reports without lines and no selected write |

Thus four of nine admitted diagnostic occurrences paired to unique explicit
writes, one had a line without a corresponding selection and four had no
upstream line. The only additional case/line signal is ordinal 4. The two
configuration pairs account for the difference between 11 cases and 9 inputs.
These results illustrate both selector and policy differences. They do not
demonstrate incorrect first-read reasoning on the parameter cases.

The first process measured the facts in the order shown below. A fresh process
used the reverse order. Answers in both processes were byte-identical. The
first-use cost visibly depends on order, so the measurements do not rank speed.
Totals include nine inspector constructions and twelve selected writes per fact.

| Fact | Build ms | First ms | Repeat ms | Reverse first ms | Reverse repeat ms | First row bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `obligations` | 2.747 | 24.600 | 0.261 | 3.440 | 0.236 | 3,583 |
| `uses` | 0.523 | 26.898 | 0.243 | 1.455 | 0.225 | 3,732 |
| `use_paths` | 0.423 | 2.822 | 0.235 | 53.044 | 0.239 | 3,732 |

Environment was Linux with Python 3.13.18, tree-sitter 0.25.2 and tree-sitter-java
0.23.5. Seven separate synthetic tests passed. The first prediction and score
files were retained. No selection, label, projection or engine change followed.

| SHA-256 | Artifact |
| --- | --- |
| `e3b134080d06931071b1078fb23f633a88bd4d7b86d0e6210dd697373cfac9d3` | Original registration before this section |
| `904a32524a840c2ee5227c794e5fe2f3fb00b08d02b9b20054bdc3585e7f95ab` | First and reverse predictions |
| `178ac8d588816003897c324b310872049b74bde6a8d491a74e38702c8c650d81` | Score with per-case details and exclusions |
