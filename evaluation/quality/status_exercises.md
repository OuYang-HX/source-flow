# Drawing status and continuation checks

This panel uses only newly written inert drawings. Its subjects are three
different conditional observations from the MITRE CWE 5.1 descriptions.
The caller supplies the meanings of the input flags, statement roles and
return channel. These meanings cannot be inferred from spelling or position
alone. Each identifier names a classroom role in the documentation only.
The results cannot establish a real defect, security impact, runtime
frequency or any behavior outside the explicit finite contracts.

## Three separate questions

* [392](https://cwe.mitre.org/data/definitions/392.html) asks whether an
  encountered drawing error lacks an error result. Either of the first two
  Boolean flags asserts an error already encountered in the drawing step.
  The declared integer result is the only status channel. The caller counts
  51 and 56 as error signals and 2 as ordinary. Compare each error input
  with its actual return. A generic error, swapped error details or extra
  reports on other inputs can still indicate every encountered error.
  This narrow question cannot establish accurate subcategories, the absence
  of spurious reports or conformance to any other return convention.
* [754](https://cwe.mitre.org/data/definitions/754.html) asks whether the
  specified recognition gate correctly checks an unusual condition. The
  caller designates the combination of the first flag and an unset second
  flag as infrequent in normal use. The actual distribution is outside the
  study. The gate is its one designated true-arm marker, required exactly
  on the infrequent inputs. Compare observed admission with the entire
  external mask. Every positive includes a missed unusual input. All exits
  return the same number, 64. This measures recognition alone, including
  a nested check or an earlier bypass. No claim is made about handling or
  reporting an error.
* [705](https://cwe.mitre.org/data/definitions/705.html) asks whether a
  completed page task resumes at the required statement. The caller labels
  one completion marker and one exact continuation site. The first ordinary
  action following completion must be that site. Pure intervening guard
  evaluations are permitted. A different marker or a premature return is
  a different landing even when the intended statement occurs later.
  Inputs without a completion impose no obligation. If completion never
  occurs the question is unresolved. All exits return 87. The examples do
  not model stack unwinding, continuations across procedures or exception
  propagation.

No observation is counted under two conditions. The ranges have distinct
semantics and generated bodies. These are conditional teaching transfers,
not an assertion of complete coverage of the three catalog definitions.

## Frozen population

The three Boolean parameters have ordinal `4 * ink + 2 * page + tone`.
Every ordinary program has eight possible inputs, ordered from all false
to all true. The code has only simple tests of immutable flags, inert
zero-argument markers and small literal returns. No loops, alias effects,
overloads, conversions, external calls, runtime exceptions or nonlocal
transfers are part of the domain. The assumed dialect accepts the ordinary
declarations as written, including C `_Bool`, with no preprocessor changes.
Primitive Boolean arguments are required, including in Python and the
ECMAScript family. The JavaScript contract explicitly sets
`booleanInputs: true`. Repeat the same 36 JavaScript requests without it
as separate abstention checks, without adding to the main denominator.

For each of Java, Python, JavaScript, TypeScript, TSX, ArkTS, Go, Rust,
C and C++, every condition contributes four deviations, four conforming
controls, three unresolved contracts and one seven-parameter limit guard.
The 36 plans share their paper models across languages. These correlated
translations test transport across syntaxes. They cannot estimate field
accuracy. In all there are 360 questions on 300 distinct texts and 5,120
required syntax positions. The 120 positive and 120 negative questions
cover 1,920 valuations with 320 independently specified deviations.
Ninety unresolved contracts add 720 mechanical witness checks. Thirty
seven-parameter guards exceed the six-parameter method limit. These
guards are not assigned domain answers. The proof protocol has eight
states and distinguishes at most three independent inputs.

Contract guards include an unbounded alternative reporting channel,
overlapping code meanings, short input masks, absent rarity or gate
designation, unreachable completion, ambiguous destinations and missing
next-action requirements. With no complete contract an apparently
well-formed trace is insufficient. A guard whose mechanism refuses the
request is separately visible.

## Evidence and scoring

1. Use `classroom_positions` and ast-grep 0.51.4 with the project ArkTS
   grammar. Fifty ordinary language-specific selectors choose functions,
   identifiers, calls, returns and integer literals. None tests a spelling,
   label or answer. Freeze exact half-open UTF-8 intervals for the function,
   all parameter declarations and condition identifiers, every marker,
   every complete return and its literal. Require all designated positions
   for that source. Unlabelled candidates stay separate. The whole review
   queue is retained, so `positiveMissed` and `negativeRetained` describe
   review retention only.
2. A prefix of three inert markers, each guarded by one immutable input,
   distinguishes valuations in the public `guarded_events` query at normal
   exit. Its state starts at zero. The three marker transitions set bits
   four, two and one respectively. All later actions preserve state. All
   states are allowed. Neither the caller's policy nor any expected outcome
   enters this query. There is no instrumentation of an existing target.
   These markers are in the original fixed snippets and have no other
   meaning. Alternate the order of the event table independently of the
   lexical sequence.
3. Query `control` for the whole function and `value` for every terminal
   literal, including terminals no input reaches. Check the full structural
   edge set, even infeasible bodies. Match declarations, exit position,
   each branch condition span and every event to its own statement.
   Branch owners may include the surrounding condition parentheses and
   statement owners may include the trailing semicolon. Exact selected
   event and literal spans do not vary. Verify every reachable witness
   against the public graph, including branch directions and the returned
   integer from the terminal reached. Require all eight distinct valuations
   with unit support and matching marker states. The independent paper walk
   traverses the handwritten action plans without using the public graph
   or protocol transitions.
4. Derive deviations using only explicit caller policy and the checked
   measured rows. Compare **the entire set of differing input ordinals**
   to the handwritten set for that plan. The hand labels are fixed before
   observing any candidate. Keep missing syntax positions, refusals, wrong
   proofs, disagreements and guard overclaims visible. A language and
   condition qualify for a comparison cell with both exact positive and
   negative evidence and no wrong proof, verdict or overclaim. Unknowns
   stay in the same denominator. The standalone runner withholds all cells
   on inconsistent replays.

## Reproduction

Use the project test environment with `AST_GREP` and `CWE_GRAMMARS` as for
the previous classroom position panels. Each named directory must be new.
The canonical JSON manifest SHA-256 is
`147649a06daaccd1c8611bc10958ed333b40aedb02a0662aa7e0b38fbae714d1`.

```sh
python -B -m unittest discover -s tests -p test_status_exercises.py
python -B -m evaluation.quality.status_exercises freeze fixed
python -B -m evaluation.quality.status_exercises run measured
python -B -m evaluation.quality.status_exercises verify measured
```

The runner keeps at most twelve single-file Inspectors, reverses the
question and fact orders on a fresh pass, and immediately repeats each
question in the opposite fact order. It preserves the two raw streams,
positions, report and timing counters separately. `verify` regrades both
recorded streams without invoking the analyzer. For integration use
`freeze()`, `manifest()`, `population(questions)`, `collect(inputs)`,
`observe(questions, reverse=False)` and `tally(answers, hits)`.
The returned cells preserve review retention. `report["grades"]` and
`report["transport"]["totals"]` are compatible with the finite panel
projection. No earlier inputs, rules or scores are changed.
