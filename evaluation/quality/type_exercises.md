# One input type policy per drawing predicate

## Scope fixed before queries

This independent panel uses the [5.1 catalog entry for 1287](https://cwe.mitre.org/data/definitions/1287.html).
Only the type requirement for one classroom drawing field is compared.
A teacher designates a single required runtime type and a closed, ordered axis
of ordinary primitive runtime types that can arrive. Each pure Boolean
predicate is the whole acceptance decision on that axis. Successive requests
are independent. They never import, compile or execute a drawing function.
No downstream behavior, real input boundary, product finding or security
outcome follows from these exercises. [351](https://cwe.mitre.org/data/definitions/351.html)
requires evidence of an insecure consequence of inadequate distinction. These
exercises supply no such evidence. No 351 question or cell is included.

The local CWE 5.1 XML from 2026-12-16 was read from the zip with SHA-256
`e04ddb2205652ad60d85116333e20b88f136229b9207b34b6b43dcff15257a56`.
The checked prior matrix is the LF-normalized 0.29 `results/finite/facts.csv`.
Its hash is pinned in `type_cases.BASE`. All five relevant 1287 cells are open.
The finite merge must check for duplicates against any later matrix as well.

## Questions, judgments and control observations

There are four paired drawing requirements in each of Python, JavaScript,
TypeScript, TSX and the ECMAScript-compatible ArkTS fragment. Each pair has
one predicate accepting exactly the required type and one admitting that type
plus one specific other type. Only these two directions are compared. The
common ECMAScript semantic tables are rendered in four dialects, so counts
describe syntax transfer of related cases. They provide no independent
estimate of general precision. Terms such as radius describe pedagogical
roles. No range or numeric conversion is implied.

| Field | Python requirement | Extra admitted | ECMAScript requirement | Extra admitted |
| --- | --- | --- | --- | --- |
| Ring count | int | bool | number | null |
| Caption | str | bytes | string | boolean |
| Visibility | bool | NoneType | boolean | undefined |
| Tint | float | int | number | string |

The requested axis order varies by question. Python's ordinary built-ins
have no hooks or subclasses outside the six specified primitive types.
A Boolean is also an instance of int, while the two exact types differ.
The script axes contain number, string, boolean, null and undefined, with
ordinary primitive semantics and the standard undefined binding. TypeScript
and TSX use an unknown parameter. The ArkTS rendering spells out the
corresponding union and is conditional on this common semantics. No source
is typechecked. The isolated function and closed axes are explicit premises.

Each dialect has eight comparisons, plus seven separate controls. Three of
these query the same predicate under different requests. Omitting the policy
must still yield a complete type table without a comparison. Changing the
required type exposes both differences. Reducing the domain then yields a
missing type only. All three stay outside the positive and negative counts.
Two well-shaped requests cover a value-dependent predicate and an over-depth
expression. Both require an explicit unknown with reasons and no residual
claims. Two malformed requests require ValueError. These test the axes
container and the acceptance bits separately. The total is 75 requests on
50 distinct sources with 20 positives, 20 negatives and 35 controls.

The independent generator supplies full hand-written membership and reach
columns for each atomic test, along with the final accepted set. It projects
these columns onto the requested order. The first type in an ordered nonempty
set supplies its witness. Tests independently check those columns using the
language relation, the connecting Boolean operation and the policy table.
There are no calls from the generator to the analyzer.

## Transport, scoring and stability

The public selection uses `Inspector.assess`, the exact function UTF-8 byte
span and the `type_partitions` fact. Contracts contain an ordered list of
axes and optional caller acceptance bits. The common finite position adapter
uses ast-grep 0.51.4 with its pinned ArkTS grammar and language-specific
function selectors. A prefix with multibyte characters precedes every
function. Identical sources share the original syntactic selection. Queries
use the original in-memory file name. Temporary observation names include
a source digest for disambiguation. No rule sees the teacher's labels.

Every answer is checked at its outer file and span and at its inner scope.
An exact answer requires explicit premises, the declaration, expression,
ordered probes with reached, true and false masks, counts, first witnesses,
extra and missing counts and witnesses, and work within the 8192 bound.
The grader uses JSON equality, distinguishing Booleans from integers.
A missing selection cannot contribute a direction. Malformed evidence,
overclaims and missing positions stay in the panel. A cell requires at
least one audited direction each way, complete transport, no wrong answers
and every control to pass. Unknown comparisons remain in their denominator.
Every comparison is conditional. All negatives remain retained and no
positive is dropped. This measures no change in a review queue.

The first invocation on each request is serialized before the immediate
repeat. A fresh reverse traversal also serializes both calls. The shared
source cache has at most 16 inspectors per direction. All four raw streams
must agree for a stable panel. Costs are separate per-request wall clocks
for view creation when needed, first query on that request and immediate
repeat. The first query may reuse an inspector. No timing threshold affects
eligibility. The frozen manifest hash is
`d659cfbac7b7577a4e318614cb4ed433aff1bae897b1704fd8f1df8190a20d1a`.

## First measurement

The public engine was
`2d0fd2c077a9a58f482d9f1014778893aa1d6777e1c0bbca3e06d3f3bc66df82`.
The type module was unchanged from its separate factual evaluation, SHA-256
`af4e65e579ddf7b3b1ac2bd2631d3a07b8da0155a7df06760bf68007a6f87f3a`.
Only the new questions here supply type-policy observations.

All 50 original function positions were collected without unlabelled
candidates. The four raw streams had identical bytes, SHA-256
`5b3448be41bc2689cd0ab6521db4a14d350712fb01ed998249b473ed2bcad9b5`.
The report hash was
`205cb4ecd0fdb46da5f5b165687502ad5f869ee326e8740518d3fe68114cd0a1`.

| Panel | Requests | Exact type tables | Unknown | Request errors |
| --- | ---: | ---: | ---: | ---: |
| Positive | 20 | 20 | 0 | 0 |
| Negative | 20 | 20 | 0 | 0 |
| Both extra and missing | 5 | 5 | 0 | 0 |
| Only missing | 5 | 5 | 0 | 0 |
| No acceptance policy | 5 | 5 | 0 | 0 |
| Value dependent | 5 | 0 | 5 | 0 |
| Over depth | 5 | 0 | 5 | 0 |
| Malformed requests | 10 | 0 | 0 | 10 |

The comparisons cover 208 type points, with 60 accepted, 148 denied,
20 extra and zero missing, and 93 original probe positions. All five
syntax groups gave four correct conditional positives and four correct
conditional negatives apiece. All 35 controls behaved as registered.
The five possible additions have 20 retained negatives and zero positive
misses. An independent invocation of the finite driver produced the same
questions, hits, public responses and projections. No prior inventory or
review decision was edited.

The first Linux run used Python 3.13.5, one low-priority CPU and a single
ast-grep thread. Over both directions, 150 first calls on each request had
a median 366.79 microseconds and nearest-rank p95 501.63 microseconds. The
process's initial invocation took 124.46 milliseconds and is included.
The 150 immediate repeats had median 247.99 and p95 323.66 microseconds.
The 100 separate inspector constructions took 16.37 milliseconds in total.
Position collection took 152.44 milliseconds. The sample includes all lanes
and has no speedup comparator.

## Reproduction

Use the project environment with the pinned grammars, ast-grep 0.51.4,
the original 0.29 finite matrix and the public type fact. Supply fresh
output directories. The test module uses synthetic answers.

```sh
python -B -m unittest discover -s tests -p test_type_exercises.py
python -B -m evaluation.quality.type_exercises freeze fresh-registration
python -B -m evaluation.quality.type_exercises run fresh-result
python -B -m evaluation.quality.type_exercises verify fresh-result
```

The verification command recalculates the frozen registration and both
grades from the saved streams and syntax hits. Check the file hashes
separately for archive integrity and engine identity. The standalone panel
exposes `freeze`, `manifest`, `population`, `collect`, `observe`, `tally`
and `verify`. The ordinary finite driver can use its existing generic calls
for the group. No modification to the historical driver is required to
reproduce the original panel independently.
