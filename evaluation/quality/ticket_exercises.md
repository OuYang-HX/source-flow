# Drawing tickets with local copies

This is a conditional classroom transfer study. All snippets are inert
syntax. The same empty marker stands for every action. A caller supplies
its exact role, ticket origins, transition rows, boundary and any applicable
obligations. No meaning is inferred from a spelling, a number, an API or a
platform. The analysis neither runs the samples nor requires them to type
check. In particular a teaching snippet may have unused local declarations.
These results say nothing about real resources, contention, production
code or the presence of a vulnerability.

## Fixed scope

Use the descriptions in the MITRE CWE 5.1 catalog for [771](https://cwe.mitre.org/data/definitions/771.html),
[775](https://cwe.mitre.org/data/definitions/775.html) and
[413](https://cwe.mitre.org/data/definitions/413.html). Only these explicitly
contracted parts of the descriptions are represented.

* **771** models one issued drawing tool. The four listed local variables
  exhaust *all* references capable of redeeming it. Copies preserve identity.
  Overwrites replace a single binding. The drawing tool cannot be recovered by
  re-creating a tag, consulting a hidden ledger or relying on automatic cleanup.
  Inspect the prefix immediately **before** the final check marker while all
  four locals are still in scope. A deviation needs the issued ticket to be
  active and absent from **every** local on that input. Keeping one alias or
  giving the tool back first is sufficient for this narrow comparison. Hidden
  references, automatic cleanup and duplicate literal origins are controls.
  Nothing is assumed about a future lifetime or a garbage collector.
* **775** models a drawing document's explicitly designated file-like handle.
  The start and end markers must refer to the same document, the end marks
  expiry, and handback is due **by normal exit**. At the exit observation a
  redeemable local binding to the handle must still exist. A handback of a
  different handle does not discharge the obligation. State 0 means idle,
  1 active, 2 expired and still due, 3 an out-of-order handback. Only 0 and 2
  are comparable here. A premature handback, a different expiry or unspecified
  handle role is unresolved. This does not measure loss of the last reference.
* **413** requires exclusive authority over the actual operand immediately
  **before and after** a marked use. On a single ticket, take sets authority
  and drop clears it. Ordinary use leaves it unchanged. Two boundary controls
  acquire at use or release at use so that exactly one side fails. Authority
  over the other ticket is irrelevant. A late take after the prefix cannot
  change the result. The contract excludes reentrancy, implicit authority
  transfer, exceptional exits and concurrent interference. A missing exclusive
  requirement, an unmodeled guard and duplicate origins are controls. No
  scheduling, lock implementation or real shared object is inferred.

Each program has a single lexical scope, two opaque tags and four explicitly
initialized integer locals, with direct copy and reassignment only. Prefixes
are acyclic. With one immutable Boolean input, both values occur and repeated
tests reuse that same value, including complemented tests. With zero inputs
there is a single empty valuation. Count a deviation when at least one
admissible input witnesses it. A negative requires all such inputs. The
declared classroom domains apply only to these exercises. Untyped JavaScript
parameters do not by themselves establish a Boolean domain for a query.

## Denominators and controls

Ten syntax variants are Java, Python, Go, Rust, JavaScript, TypeScript, TSX,
ArkTS, C and C++. The ten renderings exercise portability of identical paper
models. They are clustered examples, not independent estimates of field
precision. Per syntax the fixed inventory is

| Condition | Deviation | Conforming | Guard | Total |
| --- | ---: | ---: | ---: | ---: |
| 771 | 6 | 4 | 3 | 13 |
| 775 | 4 | 5 | 3 | 12 |
| 413 | 7 | 4 | 3 | 14 |
| All | 17 | 13 | 9 | 39 |

There are 390 questions on 330 distinct files, 170 deviations, 130
conforming controls and 90 outside-scope questions. Reused files test
different obligations or transition tables. The auxiliary lane repeats only
nine JavaScript requests that have a Boolean parameter with the extra
`booleanInputs: true` declaration. Its refusals and answers are reported
separately and never replace ordinary answers or increase the denominator.

1. **Position transport.** Reuse `classroom_positions` with ast-grep 0.51.4
   and the pinned ArkTS grammar. Forty ordinary syntax kinds carry no verdict.
   Require all 5,780 designated half-open UTF-8 spans across the distinct
   files. They locate the method, declared Boolean input if present, origins,
   every local write and copy source, full marker calls and actual operands.
   Record unlabelled candidates separately. Keep the whole review queue,
   including every conforming question. The compatibility fields
   `positiveMissed` and `negativeRetained` describe that queue only.
2. **Mechanism.** Ask the public Inspector for `control` and `alias_events`
   on the same precise call or whole function at normal exit. Normalize
   declaration, ticket and event indices by source evidence. Alternate the
   request order of tickets and markers. Require exact positions including
   the normal exit point, every local write, its source, and call operands.
   Check every witness against the public CFG from entry to the target. Check
   each edge and branch direction, the projected lexical statement sequence,
   the representative valuation, all before/after states, bindings and last
   event tickets. Compare support counts over the full valuation set, all
   event pairs including absence, state summaries, protocol acceptance and
   reachability against `paper`. The paper ledger operates on action meanings,
   independent of the transition matrices sent to the engine. Unsupported
   responses must be explained and carry no purported witnesses or states.
3. **External comparison.** Apply `compare` to the policy and the observed
   witnesses alone. Check against hand labels after mechanism checks. A
   protocol's overall acceptance alone cannot identify the required ticket.
   Unknown, missing positions, incorrect decisions, malformed proofs and
   guard overclaims stay visible. Distinguish guard abstention after a full
   proof from an unresolved mechanism. A language and condition qualify for
   the additions list only with at least one exact deviation and conforming
   witness, no incorrect decision or proof including the supplemental lane,
   and stable replay. Report incomplete coverage even for qualifying pairs.
   No case changes any previously registered denominator.

## Replay

Use an installed project test environment with `AST_GREP` and `CWE_GRAMMARS`
as for the other classroom position panels. Each output directory must be
new. The input lock is checked before any observations. The canonical JSON
manifest SHA-256 is
`6ece1ba1db1019f84d2a37879bc7b5563768be127628d59a0672da9235924b26`.

```sh
python -B -m unittest discover -s tests -p test_ticket_exercises.py
python -B -m evaluation.quality.ticket_exercises freeze fixed
python -B -m evaluation.quality.ticket_exercises run measured
python -B -m evaluation.quality.ticket_exercises verify measured
```

`run()` returns stable data without timings. Supplying an output directory
also saves syntax hits and both orders of raw answers, timing counters,
stability checks and the report. Each order uses its own bounded cache
of up to sixteen single-file Inspectors. Repeat each query immediately
with reversed fact order and also replay the reversed question sequence.
`verify` regrades both stored streams without new observations. Call
`tally(answers, hits)` for a separate audit. Preserve changed, missing
and rejected results when comparing another version.
