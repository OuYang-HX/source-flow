# Conditional bounds on Java local expressions

This is a fixed classroom transfer panel. The only software observation is
`Inspector({file: source}).at(file, start, end, facts='inferred_constraints')`.
All data are new hand-authored snippets of static methods for fictional drawing
calculations. No application, external test corpus or candidate source was used
to choose their contents. Never compile, import, run, or reflect over the Java.
Treat each source string as analyzer input only.

## Scope and commitment

The denominator is 342 selected expressions in 332 independent source strings,
across 80 family labels. The panel keeps 225 selections from ordered comparisons
and copies, 85 from guarded small arithmetic and 32 from signed extrema and
conversion order. There are 250 proper images with narrower endpoints, 18 proper
disconnected images with a full-width hull, 52 full-domain controls and 22
empty-domain controls. Eight have a non-type boundary outside the portable JSON
safe-integer band. No row can be removed based on an answer. Repeated parameters
share a template across primitive kinds. Report selection counts, never an
independent-project or iid success probability.

The logical unit is one UTF-8 half-open target in a single named, in-memory
snapshot. Every integer argument independently spans its declared primitive
domain. Each Boolean has both choices, held constant between reads. The selected
value is measured when its evaluation finishes normally. Early exits, skipped
operands and prior abrupt completions never supply values. The method's final
return conversion does not change the type of the selected operand. There are
no boxed values, implicit caller restrictions, dynamic calls or object aliases.
A copy of a primitive is a value at the moment of assignment.

The selected result types comprise 51 byte, 46 short, 46 char, 120 int and 79
long expressions. Signed ranges are two's complement and char is unsigned.
Integer promotion occurs before arithmetic and the arithmetic result wraps at
that operation's promoted width. In particular widening after int arithmetic
does not undo wrap. Integer division truncates toward zero, division by zero
has no normal image and minimum signed value divided by negative one returns
the minimum signed value. Narrowed storage keeps the target low bits.

Normative references are the Java SE 21 Language Specification sections
[4.2.1 and 4.2.2](https://docs.oracle.com/javase/specs/jls/se21/html/jls-4.html#jls-4.2.2),
[5.1.3](https://docs.oracle.com/javase/specs/jls/se21/html/jls-5.html#jls-5.1.3),
[5.6](https://docs.oracle.com/javase/specs/jls/se21/html/jls-5.html#jls-5.6),
[14.9](https://docs.oracle.com/javase/specs/jls/se21/html/jls-14.html#jls-14.9),
[14.17](https://docs.oracle.com/javase/specs/jls/se21/html/jls-14.html#jls-14.17),
[15.17 and 15.18](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.17),
and [15.23 and 15.24](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.23).

## Labels and independent audit

The case file supplies a closed-form image or a small exact enumeration before
any observations. The independent audit works from family descriptions and
declared input bands. It uses a second calculation, never engine predictions.
Both calculations share the mathematical problem definitions. Neither checks
the Java with a compiler. A transcription error in a common problem definition
would be a residual threat to validity.

* For threshold predicates the comparison result is constant between cuts at
  each threshold and its immediate successor. Split the integer line there.
  Each feasible outcome contributes a whole cell, an assigned constant, or
  the full independent coordinate. Union the contributions by a separate
  count-difference sweep, including the alternatives of Boolean control.
* For bounded arithmetic the prefix admits exactly 19 possible input values.
  Exhaust that interval, keeping correlations between copies and skipping
  exceptional operations. Signed narrowing uses an independent byte conversion.
* At the signed extrema the selected guards isolate up to three consecutive
  values. Addition and subtraction by one are monotone except at the unique
  modular seam. Analyze that seam directly for whole-domain comparisons.
  Full and empty comparisons against a type extremum follow from the declared
  domain. Small windows straddling the wire threshold are enumerated exactly.
  The audit converts the fixed-width residue back from signed bytes.

Answers use sorted disjoint closed integer runs and decimal strings for
cardinality. The in-memory integers and offline records require an exact JSON
integer reader such as the Python standard library. Do not round through a
JavaScript Number. The manifest pins SHA-256 of sorted-key UTF-8 JSON with
two-space indentation, unescaped Unicode and a terminal LF. Each question ID
depends only on the file name, source and selected coordinates. The score
module pins the entire question, label and independent projection digests.

## Fixed scoring

Interpret finite values and interval as simultaneous constraints. Test each
for dropped reachable values, flag inconsistent pairs, and use the intersection
for numeric scoring. A missing numeric endpoint can be closed only at a known
type bound, with the returned storage type equal to the independently derived
type. Two missing endpoints cannot establish a bound. Keep raw out-of-band
numbers, exact nonportable endpoints and incomplete replies as separate data.
Finite sets never manufacture an omitted interior value.

The numeric categories partition selections before the separate support check.

* An incomplete reply is protected on a full or empty image. It is unknown on
  every proper nonempty subset, including those with a full-width hull.
* A complete claim on an empty image is vacuous. On any nonempty image a
  missing value is an exclusion. A covering claim on a full image is a
  full-claim with no narrowing credit.
* Exact-set or exact-interval means equality of all reachable values. A tight
  interval across holes earns tight-hull only. A finite superset with both
  extrema tight earns extra-values. Other covering supersets are wide.
* A missing reply or unscorable complete result is malformed. Exceptions
  retain their class name only, with no message or filesystem location.

Strict success requires valid metadata and positional support, plus exact set
or interval equality or a protected abstention. Report exact and protected
counts separately. Tight support additionally accepts a tight interval across
holes, excluding protected controls. The extrema count also admits a finite
superset with exact endpoints. Sound support includes all valid enclosures on
proper subsets. The exclusion count must be read independently of gains.
Component exclusion counts can overlap and must never be added together.

The outer file, language, line and byte selection must match. All evidence
must use that file, a nonempty role and a real nonblank source span on UTF-8
boundaries with its correct one-based line. Complete answers require evidence
and matching storage type and basis. Incomplete answers require reasons and
no residual constraints. Store evidence roles and the original replies.
Position checks cannot certify logical entailment of every cited node.
No credit is inferred from the presence of a guard alone.

## Reproduction

Run at the repository root in the existing project Python environment.
All output directories must be fresh. First self-test and lock the input.
```sh
python -B -m unittest discover -s tests -p test_local_predicates.py
python -B -m evaluation.quality.local_predicates freeze fixed
```

For each engine snapshot use that snapshot's public package on the Python
import path, keeping the panel and fixed directory unchanged. Replace the
output name for the second measurement. Verification and comparison reread
the saved original answers without importing either engine.
```sh
python -B -m evaluation.quality.local_predicates run fixed baseline
python -B -m evaluation.quality.local_predicates verify fixed baseline
python -B -m evaluation.quality.local_predicates run fixed candidate
python -B -m evaluation.quality.local_predicates verify fixed candidate
python -B -m evaluation.quality.local_predicates compare fixed baseline candidate
```

The first pass persists before the reverse pass begins. Each pass creates
one view per contiguous source. The repeated selections share that view.
Different sources reuse the same Java filename to expose accidental state
sharing. Start fresh for reverse traversal, restore canonical order for
comparison and retain both answers. Preserve changed replies and changed
scores separately. The stable in-process run excludes all timing data.

Receipt sourceDigest is SHA-256 of the canonical relative-path to SHA-256 map
of Python modules in the package. Timings include view creation, public
observation and JSON snapshotting. They exclude importing the engine, hashing
the package, scoring and record writes. Single-process single-core measurements
are descriptive. A one-off latency delta is not a benchmark distribution.
Do not release either arm's material until the second candidate is frozen.

