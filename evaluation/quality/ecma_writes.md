# First lexical read after an ECMAScript-family local write

## Registration

This is a controlled exercise on small layout functions, with the same
operation model for JavaScript, TypeScript, TSX and ArkTS. The observation
starts **after** the selected write completed normally. It ends at the first
direct read of that definition, an overwrite before such a read, function
exit or an infinite continuation with neither a read nor an overwrite. No
source is compiled, loaded or executed. The generator, oracle and score run
without importing an analyzer. The registered labels were derived independently
of the candidate implementation and of external lint examples.

The vocabulary follows [ECMAScript assignment evaluation](https://tc39.es/ecma262/multipage/ecmascript-language-expressions.html#sec-assignment-operators),
[logical operators](https://tc39.es/ecma262/multipage/ecmascript-language-expressions.html#sec-binary-logical-operators),
[block declarations](https://tc39.es/ecma262/multipage/ecmascript-language-statements-and-declarations.html#sec-let-and-const-declarations)
and [iteration](https://tc39.es/ecma262/multipage/ecmascript-language-statements-and-declarations.html#sec-iteration-statements).
TypeScript and TSX use only the common scalar constructs after
[type erasure](https://www.typescriptlang.org/docs/handbook/2/basic-types.html#erased-types).
The ArkTS group uses the same operations on numbers and booleans, with
reference to the public specification mirror on
[expressions](https://yoyocat.github.io/ArkTSSpec/7_expressions.html)
and [statements](https://yoyocat.github.io/ArkTSSpec/8_statements.html).
These are source-operation labels. They make no claims about build acceptance
or warnings from any particular compiler.

Each nonliteral guard evaluation has independent true and false successors.
Only a Boolean literal tested directly can prune a branch in this model.
No input correlations, induction invariants, range constraints or inferred
runtime values enter the proof. For example, a loop guarded by a parameter
can enter, skip or continue indefinitely on this graph. Short circuiting
visits the left operand first and visits the right operand on its enabling
edge only. Arithmetic operands in the ordinary group are local numbers.
No external effects or implicit user conversions are required.

The unit of a read is a lexical binding. Copying out the value already
reads it. A later use of the copy cannot move that first read. A different
binding with identical spelling leaves the outer definition untouched.
The right side of a simple assignment runs before the new store. Compound
assignments and updates take the old value first. When an update itself
is the selected write, its read of the preceding definition is outside
the observation.

## Independent oracle

Each template gives the source with position markers and a separate path
description. Markers are removed before querying. They supply the byte ranges
of the selected write, first reads and overwrites. They do not classify the
paths. The oracle uses a map from first events to representative paths.

1. A fragment can reach a read, overwrite, exit, cycle, break, continue or the
   next fragment. Sequence appends its second fragment only at a `next`
   endpoint. Earlier completed events absorb later operations.
2. A branch joins the alternatives of the two arms, with a decision recorded
   for each path. Equal endpoints are kept once with a shortest witness.
   The data set includes the full ordered product of four elementary arm
   behaviors. A shared tail resolves any arms without an earlier event.
3. A loop consumes local `break` and `continue` endpoints. Breaking enters the
   following fragment. When a lap can finish without touching the selected
   definition, a repeatable back edge witnesses a cycle. The guard can also
   leave the loop wherever the test permits. In a post-tested loop the body
   precedes the first test.

For this grammar any finite first event after one or more clear laps can be
reached without those laps. Remove them and choose the same remaining
successors, which are independent by definition. Repeating a clear lap
instead gives an infinite first-event-free path. Conversely a cycle in
this finite structured graph must contain a back edge. The construction
therefore handles infinite paths without choosing an unrolling depth.
There are no nested loops in this exercise.

| Label | Required endpoints |
| --- | --- |
| `must` | At least one read and no non-read endpoint |
| `never` | At least one non-read endpoint and no read |
| `may` | At least one read and at least one non-read endpoint |
| `unknown` | Deliberately outside the observation contract |

Non-read endpoints are overwrites, exits and cycles. An exit combines
fallthrough and explicit returns. A cycle reports existence of infinite
non-reading behavior without identifying a particular loop header. The
five protected templates concern mistaken selection, indirect storage,
capture, a call and exceptional control syntax. They test abstention only.

## Frozen denominator

There are 84 templates, rendered in each of four language modes. The typed
editions share text. The 336 distinct file/source/range queries cover 168
distinct source texts. Shared templates are dependent observations and do
not multiply the number of independent control-flow designs.

| Family per language | Must | May | Never | Protected |
| --- | ---: | ---: | ---: | ---: |
| Linear and copies | 7 | 0 | 5 | 0 |
| Following updates | 6 | 0 | 0 | 0 |
| Selected assignments and updates | 4 | 0 | 4 | 0 |
| Ordered pairs of branch arms | 4 | 8 | 4 | 0 |
| Conditional evaluations | 3 | 5 | 1 | 0 |
| Short circuit | 2 | 5 | 1 | 0 |
| Loops | 4 | 7 | 3 | 0 |
| Shadowing | 1 | 2 | 3 | 0 |
| Boundaries | 0 | 0 | 0 | 5 |
| **Per language** | **31** | **27** | **21** | **5** |

Across the four modes the expected inventory has 256 read sites, 108
overwrite sites, 88 exits and 28 cycles. It records a representative witness
for each distinct endpoint per query. The frozen machine-readable labels are
the source of all case-level counts and locations.

## Public observation and score

Query `Inspector.at(file, start, end, facts="uses")` at the selected
identifier, then read `facts.uses`. Each input starts with a fresh inspector.
Immediately serialize the first response before repeating the query on the
same instance. Wall times for construction, first queries and repeats are
recorded separately from the canonical prediction file.

* The envelope has `kind="local-write-uses"`. A complete answer has status
  `must`, `may` or `never` with consistent, nonempty evidence for every
  claimed direction. An incomplete `unknown` needs a reason. No particular
  partial evidence is required for an unknown.
* The origin `definition` and each entry of `firstUses` supply `file`,
  one-based `line`, half-open UTF-8 `byteOffset`, and nonnegative integer
  `id`, `block` and `slot`. All first reads must have the same slot as the
  origin. These graph numbers are local. They are never compared across
  versions or templates.
* A `stops` entry with `kind="overwrite"` supplies the next write's file,
  line, byte range and a nonnegative integer `definition` reference. Stops
  of kind `exit` and `cycle` are aggregated by kind. Only the origin,
  distinct read and overwrite coordinates and the two aggregate terminals
  are compared against the oracle. The raw first and repeat responses
  remain available for inspection.
* A full match requires the right status and every required site. Wrong
  status, wrong origin, missing or extra endpoints, invalid records,
  unresolved ordinary inputs, unexpected certainty on protected inputs,
  missing results, exceptions and unstable answers are reported separately.
  Source order, hashes and row counts are verified. No later change to an
  implementation may rewrite this registration or replace the first run.

## Reproduction

Create an unused private directory and run the protocol-only steps first.

```sh
mkdir trial
python -B -m evaluation.quality.ecma_writes freeze --inputs trial/inputs.json --labels trial/labels.json
python -B -m unittest -q tests.test_quality_ecma_writes
```

For a subsequent independent observation, record the engine digest, run
the predictor with inputs only, seal its output and score in a second step.

```sh
python -B -m evaluation.quality.ecma_writes predict --inputs trial/inputs.json --predictions trial/answers.json
sha256sum trial/answers.json
python -B -m evaluation.quality.ecma_writes score --labels trial/labels.json --predictions trial/answers.json --out trial/score.json
```

| SHA-256 | Registered artifact |
| --- | --- |
| `7614ada43c588901079cdd05adc6a9cc3ad79cfdf4faae40e6d8078198f894b0` | Neutral inputs |
| `3536654f2ef0aaf20b3bd4bdb6a31e7c9efb500508fec64eec38134797bc9160` | Labels and paths |
| `29ee9675de18ab26dd945cf81d53f55a92c7dad586071007cbae858c9c3e5a90` | Generator and scorer |
| `76c967d84b94ef32a16ac7b9781ffb3b07a404eba15b3b47978a1342ba5e108e` | Synthetic protocol tests |

The registration includes protocol self-checks with simulated responses only.
There are no analyzer measurements in this document.
