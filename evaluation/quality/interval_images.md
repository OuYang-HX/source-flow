# Signed integer interval images

## Blind protocol

For an operator and two **independent** closed operand intervals, request
the signed interval containing every normal result. A tight answer is
the smallest such interval. Holes within it incur no penalty. Mathematical
witnesses are plain numbers. No Java compiler, generated source or program
execution is involved. Registration and the normal unit tests never import
the candidate.

Use promoted 32-bit and 64-bit Java integer values within the corresponding
signed range. See [JLS §4.2.1](https://docs.oracle.com/javase/specs/jls/se21/html/jls-4.html#jls-4.2.1).
The scalar reference uses these independent constructions.

* For [integer bit operations](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.22.1),
  write both inputs as fixed-length binary strings and apply a four-entry
  Boolean truth table to each digit pair. Read the resulting pattern as a
  signed integer.
* For [division](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.17.2)
  and [remainder](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.17.3),
  divide absolute magnitudes with integer arithmetic. Give the quotient
  the sign of the ratio and the remainder the dividend's sign. Normalize
  the quotient to its signed width. The minimum value divided by negative
  one returns the minimum, with remainder zero. Skip a zero divisor.
  An all-zero divisor interval requires a `ValueError`.
* For [shifts](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.19),
  reduce the distance modulo the left operand width. Multiply by the
  corresponding power of two for left shifts, use floor division for
  arithmetic right shifts and divide the unsigned residue for logical
  right shifts. Restore signed representation, including a distance of
  zero. These inputs use the same signed width on both sides.

The reference never uses floating-point division. The labels record the
number of normal and exceptional operand pairs and two attaining witnesses
for nonempty bounds. The enumerator breaks ties in ascending operand order.

## Denominators before candidate access

| Java group | Queries | Evidence |
| --- | ---: | --- |
| Short intervals | 3,310 | 39,542 concrete operand pairs, including exceptional pairs |
| Wide intervals with proofs | 66 | Algebraic bounds, with attaining pairs checked numerically or a proof of an empty domain |
| Wide interval probes | 80 | 13,376 sampled pairs, with only the extreme sampled witnesses used in scoring |

The 3,456 unique Java queries comprise 3,316 exact nonempty hulls, 60
all-zero divisor cases and 80 probes. The 136 mixed-zero queries retain
all normal results. Short intervals cover both signed extremes, zero,
small signed values, power-of-two boundaries, negative distances, mask
periods, division overflow and a separate small-number sweep. Each short
product is capped at 256 operand pairs.

Proofs for the wide group use the following bounds. Every claimed
nonempty endpoint also has an explicit operand pair in the frozen ledger.

* Zero and all-one masks give constants, identities or complements.
  An AND with a nonnegative mask clears the sign bit and leaves a subset
  of its set bits. OR with a negative operand sets the sign bit. XOR of
  matching signs clears it and XOR of opposite signs sets it.
* Division by one reaches the entire signed range. Division by negative
  one reaches the minimum through overflow and the maximum from the
  adjacent dividend. Dividing by two halves the extremal magnitudes with
  truncation toward zero. Remainder magnitudes are strictly smaller
  than the divisor magnitude and preserve the dividend sign when nonzero.
* A zero masked distance makes every result reachable when the left
  interval is full. All positive left-shift distances produce an even
  result, and the largest distance leaves only the sign bit. Positive
  signed right shifts have their outer bounds at distance one. Logical
  right shifts of positive distance clear the sign bit. The largest
  distance yields just a sign extension or a single unsigned bit.

For the 80 probes the only admissible soundness failure is a concrete
reachable result outside the reported bounds. A successful probe indicates
that the recorded points were included. It supplies no proof of tightness
or of inclusion of all untested points.

The optional **four-bit toy** is a distinct mathematical exercise. There
are 136 nonempty intervals on −8 through 7. Each of the five non-shift
operators receives every ordered pair, giving 92,480 queries, 3,329,280
concrete pairs, 92,208 nonempty hulls, 272 empty domains and 19,312 mixed
domains. Four bits are outside Java's integer types. This group has no
effect on the Java score and is excluded from routine unit tests.

## Locked files

Use compact, sorted-key ASCII JSON, one object and one LF per row.
Integers include exact decimal values beyond 53 bits. Read them using
arbitrary-precision integers. The input and label digests separately
concatenate the encoded query and label objects in row order. The full
ledger digest covers both together and is checked before replay.

| Suite | Part | SHA-256 |
| --- | --- | --- |
| Java | Input | `3d9c9e8de28899ecf3ac784fc329cdea32230297a8fb966b2959da0232f4c376` |
| Java | Labels | `b005efe0b7dcf92027a64e1c1c6ad4134571356612c46a9fcad17882a33776a9` |
| Java | Ledger | `58758ae56dd8426368c3b258f7acf0e6a3c12257418f2840910e64a58badac2d` |
| Toy | Input | `d7aa8c421b8ccab096cab054393e64b65d528324b56b9f47527f00ce7142aa9c` |
| Toy | Labels | `86363a65395f1a97ec37513a57b208a9db72d29d5f251d95c76a4e15afee7de7` |
| Toy | Ledger | `5e9d0fe815611291b5de036c9a8194868bc03c782937d83a572700ad3017e797` |

## Scoring and resource accounting

The replay entry point is
`_image(op, alo, ahi, blo, bhi, bits, budget)`. Each main query receives
a fresh budget of 32,768 steps. On the 146 wide Java queries only, replay
separate reduced budgets of 0, 32, 256 and 4,096 steps, giving 584 calls
in their own batch. These calls never inflate primary denominators.
The budget counts nonnegative integer debits and raises `ValueError`
on exhaustion. The report includes successful debits, attempted charges,
zero-call rows and denied work. These are cooperative work counters.
They cannot reveal uncharged computation.

Require an ordered pair of Python integers in range. An exact nonempty
hull is `tight`, `loose` or `omitted`. Loose results record lower and upper
extra widths in integer units. Omissions retain concrete triples of two
operands and their result. A covered probe is `noCounterexample`. An empty
domain is `refusedEmpty` on an ordinary refusal, or `answeredEmpty` on a
returned interval. A nonempty refusal is `unknown`. Budget refusal,
malformed results, invalid charges, returning after denial and unexpected
exceptions have separate categories. Preserve the complete denominator
even for these cases. The deterministic report includes per-cell counts
by budget, width, operator and group, as well as the raw response digest.

Process CPU time wraps the candidate call alone, including the budget
object's bookkeeping. It excludes input generation, disk I/O and scoring.
Nanosecond samples and summary statistics are separate from answer hashes.
The summary uses the lower median and nearest-rank 95th percentile.
Repeated timing runs should keep their own directories.

Run the small reference checks independently.

```sh
python -B -m unittest discover -s tests -p test_interval_images.py
```

For explicit offline replay, choose fresh ledger and output paths. Candidate
access begins only with the replay command.

```sh
python -B -m evaluation.quality.interval_images freeze java java.jsonl
python -B -m evaluation.quality.interval_images replay java java.jsonl --out first
python -B -m evaluation.quality.interval_images replay java java.jsonl --out repeat --verify first
```

Only when the candidate supports the separate toy width, run the optional
full matrix outside CI.

```sh
python -B -m evaluation.quality.interval_images freeze toy toy.jsonl
python -B -m evaluation.quality.interval_images replay toy toy.jsonl --out toy-results
```

## First blind replay

The isolated candidate module had SHA-256
`6c3372155264ab7825cc16aa63c88b1ca463b628dd2889efc4fc9704d81a5300`.
The preregistration, references and ten mock or scalar tests were completed
before the candidate became available to replay. Its source was excluded
from oracle design. The scoring script and both locked ledgers remained
unchanged.

| Main group | Tight hulls | Empty domain correctly refused | Probes containing all witnesses | Missing witnesses | Loose hulls | Unknown or budget refusal |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Java, 32 and 64 bits | 3,316 | 60 | 80 | 0 | 0 | 0 |
| Four-bit toy, separately | 92,208 | 272 | n/a | 0 | 0 | 0 |

No malformed outputs, invalid charges, answers after budget denial or
unexpected exceptions were recorded. The 80 Java probes support only
the witness checks. Even an exact match on all the short ranges cannot
prove soundness for every 32-bit or 64-bit interval.

| Java control budget | Refused on budget | Tight | Empty refusal | Probe witnesses included |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 146 | 0 | 0 | 0 |
| 32 | 77 | 45 | 4 | 20 |
| 256 | 38 | 54 | 4 | 50 |
| 4,096 | 0 | 62 | 4 | 80 |

Each control budget applies to the same 146 wide intervals. Across the
584 calls, all 261 charge denials led to budget refusal. In the Java
main batch, reported steps had median 5, 95th percentile 513 and maximum
2,233. The four-bit batch had maximum 93. None of the full-budget calls
skipped the counter.

One Linux worker pinned to one CPU recorded 274.135 ms for the first
Java main batch. The individual call median was 8.640 microseconds and
the 95th percentile 272.800 microseconds. Two clean-process repeats took
270.133 and 268.606 ms. Raw results, charges and classifications were
byte-identical across all three runs. The separately timed toy main
batch took 2.714 seconds. These times exclude registration, parsing
the ledger, scoring, result serialization and file access.

A separate post-run audit read only the recorded ledgers and results.
It independently recomputed the 39,542 Java short-domain and 3,329,280
toy operand pairs using integer bit operations, floor division corrected
toward zero and signed conversion. It rechecked all 6,792 Java and
184,416 toy endpoint witness records, including repeated endpoints for
singleton results. The wide probes retain their original limited scope.

Deterministic response SHA-256 values for the first replay are
`4e067cfc199213182ec256cfda727f71ba9a5ed9cc596e34414c2875e08e4af7`
for Java main,
`45af1154351c19793fc5939e6b8145a4c092feb2416c979aa367dc6322c6af56`
for Java reduced budgets and
`a5b6cb050a9a86cd785df003057ae7e8e01ea035b4e3ba7aa998f15bd84e0a4a`
for toy main.
