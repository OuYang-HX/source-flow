# Anonymous operand census

This is a measurement of the existing six-cohort classroom replay. It
adds no cases, policies or accuracy claims. The fixed input trace,
original ledger and every action histogram total matched the frozen
reference. One instrumented pass took 453.47 seconds on one low-priority
worker. That time includes collection and should not be treated as an
engine benchmark.

## Denominators

The counting unit is an admitted operand observation. The two profiles
overlap and must never be summed. Multiple observations can refer to one
program or one expression. Each observation contributes once to its final
arm per profile. The totals in the first two columns include every admitted
observation, including non-integral ones. The last columns restrict that
same census to declarations of primitive integral type.

| Profile | All retained | All resolved | Integral observations | Integral retained | Integral resolved | Initially resolved, finally retained |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Basic | 42,868 | 7,861 | 46,876 | 39,134 | 7,742 | 754 |
| Guarded | 41,224 | 7,778 | 45,364 | 37,622 | 7,742 | 752 |

For the basic integral observations, 8,496 were initially resolved.
The original decision stage deferred 754 of those and left 7,742 resolved.
The retained count already includes the 754 alongside 38,380 initially
retained observations. The identities are 38,380 + 754 = 39,134 and
39,134 + 7,742 = 46,876. In the guarded profile, the corresponding
identities are 36,870 + 752 = 37,622 and 37,622 + 7,742 = 45,364.

The old decision stage first selects the profile's candidates inside one
isolated input group. It buckets them by file, method and existing category.
It retains initially resolved positions with multiple candidates in such
a bucket. A separate length-specific guard can also defer an initial
resolution. The sealed observer counts the two-stage transition and does
not separate those two deferral causes. These are candidate actions. A
resolved operand leaves that profile's candidate queue. Neither a retained
nor a resolved position implies a particular verdict for its containing
scenario. There is no breakdown by outcome label.

## Descriptive evidence

| Retained integral observation | Basic | Guarded |
| --- | ---: | ---: |
| Full declared type interval | 20,546 | 19,128 |
| Narrower set or interval | 12,760 | 12,758 |
| No confirmed extent | 5,828 | 5,736 |
| Local declaration | 30,896 | 29,664 |
| Formal parameter | 8,238 | 7,958 |
| Dominating condition mentions the slot, full interval | 8,668 | 7,250 |
| Dominating condition mentions the slot, unresolved extent | 3,418 | 3,326 |
| Unresolved call evidence with a full interval | 11,596 | 10,570 |

Rows from different dimensions overlap. Each profile has 7,742 resolved
integral observations, all narrower than their type, including 140 formal
parameters. The basic retained set has 1,888 observations with field
provenance, but its selected operands all bind to parameters or locals.
Evidence about an earlier field must not be read as a field binding of the
selected identifier. There were no observed field-form or unbound selected
identifiers and no explicit work-limit reasons in this registered integral
stratum. That does not establish general field or budget coverage.

## Useful follow-up questions

1. **Which guard facts actually constrain the current value?** In the
   basic retained set, 8,668 observations have both a dominating reference
   to the same slot and its entire declared range. Another 3,418 have a
   dominating mention and unresolved extent. An earlier write, a control
   join or a tautology can make this entirely appropriate. Independent
   classroom tests should vary entry assumptions, intervening writes and
   whether both arms rejoin. No narrowing follows just from a mention.
2. **Where does call uncertainty enter the proof?** In the basic retained
   set, 19,577 observations have unresolved call evidence, including 11,596
   full intervals. Yet the same role appears in 1,426 resolved observations.
   The role can accompany an independent bound. Separating value-producing
   calls from control or unrelated effects would be more informative than
   treating all such evidence alike. The retained set also has 5,468
   parameter observations at the full declared range. An open entry
   can legitimately admit that entire range.
3. **What is lost at the reporting boundary?** Of the 5,828 basic
   unresolved extents, 2,448 have a 64-bit integral declaration. The
   existing representation can omit endpoints outside exact JSON number
   precision. An absent endpoint alone cannot distinguish representational
   loss from a genuinely unknown bound. A separate neutral test can compare
   solver-internal bounds with their transported representation.

These are overlapping associations and follow-up hypotheses. They are not
counts of recoverable decisions. The observed reasons include unresolved
calls, declaration limitations and other generic uncertainty. No decision
was changed in response to these counts.

## Verification

From the unpacked directory run the standard-library check without any
project dependency or classroom archive.

```sh
sha256sum -c SHA256SUMS
python3 -I -B check_aggregate.py | cmp - summary.json
```

The check validates the sealed receipt, all two- and three-dimensional
marginals, and reconstructs the compact summary. The large aggregate
contains only anonymous tables and measurement metadata. The post-run
summary and checker are separate from the sealed measurement protocol.

For an authorized independent replay use the original program version,
selector and provider identified by `registration.json`. Set the variables
in `lattice_census.md` and run the following from this existing package.
The registration and reference output are exclusive and must remain intact.

```sh
sh replay.sh test
sh replay.sh verify aggregate
sh replay.sh run fresh
sh replay.sh verify fresh
cmp aggregate/aggregate.json fresh/aggregate.json
```

The four tests use synthetic drawing syntax and a label-free mock accounting
loop. The reference source archive, per-item material, ledger contents,
outcome labels, credentials and machine paths are absent. No archive or
sample program is required for the offline marginal audit.
