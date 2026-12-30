# Java integral storage protocol

## Registered scope

Hand-authored drawing arithmetic exercises are inert Java text. Only syntax
positions are parsed. No generated program is compiled, loaded or executed.
Each unique snapshot has a single whole return-expression query. In
particular, the target of an assignment is never mistaken for a read. Each
request uses an exact half-open UTF-8 byte interval and
`Inspector.at(file, start, end, facts="state,constraints")`.

The mathematical model uses the integral ranges of [JLS §4.2.1](https://docs.oracle.com/javase/specs/jls/se25/html/jls-4.html#jls-4.2.1),
the [conversions and promotions in §5](https://docs.oracle.com/javase/specs/jls/se25/html/jls-5.html),
[integer literal syntax in §3.10.1](https://docs.oracle.com/javase/specs/jls/se25/html/jls-3.html#jls-3.10.1)
and [expression semantics in §15](https://docs.oracle.com/javase/specs/jls/se25/html/jls-15.html).
A destination with lower bound L and cardinality M stores L + ((x − L) mod M).
The four signed types have widths 8, 16, 32 and 64. An unsigned char has
width 16. The arithmetic expression first uses promoted int or long width.
Shifts use the promoted left width and reduce the count modulo that width.
Signed division truncates toward zero. Updates and compound assignments
convert back to the destination. The expression result of a postfix update
precedes its write. The input domains use explicit enumeration, complete
closed integer ranges or algebraically empty paths. No extrapolation from
sampled values is permitted. The private answer file stores mathematical
integers as lossless decimal strings.

## Draw and denominators

Each of 56 shared template families includes byte, short, char, int and
long. Twelve further families cover transport and recovery of long values.
The 14 dimensions cover definitions, assignments, prefix and postfix
updates, compound operations, promotions, nested conversions, branches,
bounds, parameter refinements, empty paths, direct calls, overloads,
transport and recovery. Within each dimension a single committed draw
holds out one quarter of the families. All width variants stay together.
One family can yield several tests. Counts describe these exercises only.

| Split | Snapshots | Small finite | Larger safe range | JSON-sensitive endpoints | Unreached |
| --- | ---: | ---: | ---: | ---: | ---: |
| Development | 219 | 184 | 13 | 7 | 15 |
| Held out | 73 | 61 | 4 | 3 | 5 |

A private 32-byte draw was fixed before querying the engine. The manifests,
IDs, labels and query order are pinned. The draw, source and individual
answers remain with the evaluator during blind testing. The offline
unit tests use a different synthetic draw and fake answers.

| SHA-256 | Digest |
| --- | --- |
| Draw | `93007612a5bf9fb6bb0454a13f20ec22e5534f938e03a3b13ef4e6b0a9859484` |
| Development inputs | `17389de1fa45f30940e07ea4ac4d01f4e32d26ccdbc11e22f15bc464f84732d1` |
| Development labels | `0961560d4e7af81cc17a325ea3ca1dcf9fc6405f7edb976173f8a3858bce7383` |
| Held-out inputs | `1bece1df58d158ab598cc13447c64bcfcf96efbb5c273b8c7829d470966c9f40` |
| Held-out labels | `c34c3c6a9c763f02f0f04efad8d43537faffdee903c5abaf87f5e6772b4d63ff` |
| Baseline engine | `a51880453156d741d4373f638510ba521f94eedca3baef08a105396be43f5b53` |

## Scoring

Report each fact independently on every position. Exact claims require
`complete=true`, empty reasons, correct language, file, line and byte range.
Retain errors, invalid shapes, changed repeated results and position
mismatches. Check a single integer or a nonempty finite set of integers
against all mathematically possible values. A strict superset loses
precision. Omitting a possible value is an error. A contiguous range
is checked by exact membership and cardinality. No type coercion of
booleans, strings or floats is allowed.

An exact interval needs both mathematical endpoints even if there are
internal gaps. A missing endpoint is unbounded. A reported endpoint
excluding any possible value is too narrow. Report wider, one-sided and
uninformative answers separately. Under the [interoperable JSON integer
range in RFC 8259 §6](https://www.rfc-editor.org/rfc/rfc8259#section-6),
bounds or values outside ±(2^53 − 1) are transport errors. A tight safe
endpoint with the other, unrepresentable endpoint omitted is recorded
separately. At a mathematically unreached position flag any value or
nonempty interval claim. Withheld answers on that group and values withheld
for transport or cardinality limits do not count as exact. Keep all
transitions against the pinned baseline, including precision losses.

The prediction phase reads only the selected query manifest. Repeating a
query and reversing order check stability without increasing the denominator.
Only the development partition is queried initially. The separate
`--holdout` switch is reserved for the later independent run.

```sh
python -B -m unittest discover -s tests -p test_storage_oracle.py
python -B -m evaluation.quality.storage_oracle freeze --draw draw.bin --out locked
python -B -m evaluation.quality.storage_oracle predict --baseline --engine "$BASELINE" --directory locked --out baseline.json
python -B -m evaluation.quality.storage_oracle predict --baseline --reverse --engine "$BASELINE" --directory locked --out baseline-reverse.json
python -B -m evaluation.quality.storage_oracle score --directory locked --observations baseline.json --out baseline-score.json
```

All output paths must be new. A candidate exposed under distinct public
fact names can be compared via an external adapter that requests those two
facts and renames only the two outer fact keys. Preserve all result payloads,
positions and errors. Apply the same scoring command to the candidate
observations with `--comparison baseline.json`.

## Initial development observations

The read-only baseline returned an aligned, stable response at all 219
development positions. Forward and reversed runs produced identical
observations and grades. The held-out partition remained unqueried.

| Storage | Positions | Exact state | Exact interval |
| --- | ---: | ---: | ---: |
| byte | 42 | 1 | 1 |
| short | 42 | 1 | 1 |
| char | 42 | 1 | 1 |
| int | 42 | 9 | 10 |
| long | 51 | 1 | 1 |
| Total | 219 | 13 | 14 |

Of the 184 small finite result sets, 13 were exact and 171 unknown. The
remaining 35 positions had no state claim, comprising 13 larger ranges,
seven transport-sensitive domains and 15 unreached selections. In addition
to the 14 exact intervals, constraints gave one conservative one-sided
bound and 14 nullness-only reports. The latter include two unreached
selections. Thirteen other unreached positions had no constraints and 177
positions were unknown. Neither fact excluded any verified value or
reported a value or bounded interval at a mathematically unreached position.

A single-process Linux run took 107.713 ms for the 219 fresh snapshots and
queries and 3.845 ms for repeats. Median and p95 were 266.74 and 430.02 µs
for fresh queries, 15.46 and 21.79 µs for repeats. These observations
include first-use costs and are specific to this workload.
The response SHA-256 is
`cb4acbc1acd7556a1fe4e7430bf98a87d92ecbb0e581cf9afaa98a0a0a45993d`.
The grade SHA-256 is
`7aa60d3371001ba7760cca37743c5eaf1590beba1be1367bbe704e242b6e2e6b`.

The public [opt-in adapter](integer_observations.py) passes the original grader two renamed fact keys. It keeps all other fields intact.
