# Retained teaching scenarios and reason bounds

This standard-library report describes a sealed classroom scoring ledger. The command reads historical counts only. It does not inspect source programs, run examples or call the analyzer. No review or filtering policy is inferred. The output gives aggregates and file digests. It carries no case identifiers, source text, filenames of examples or example-level labels.

## Reproduce

Use Python 3.10 or newer. In a clean unpacked directory, set `LEDGER` to the existing historical results directory. The required files are `cases.jsonl` and `report.json`. For the full archived comparison use the same `trace.json`, `paired.json`, `marginal.json` and `check.json` as the original run. The optional files provide extra checks and do not affect the central queue counts.

```sh
python3 -B -S -m unittest discover -s tests -p 'test_queue_profile.py' -v
python3 -B -S -m evaluation.quality.queue_profile "$LEDGER" --profile guarded --output repeat.json
```

An existing output file is never replaced. Omit `--output` to write to stdout. The `profile(directory, name="guarded")` entry point returns the same object. The standalone `capacity_bounds(capacities, k, total)` accepts positive retained capacities for one sign and nonnegative site counts. The generic `summarize(records)` takes labeled `Record` objects with no case identity.

Compare `source.digests["cases.jsonl"]` and `summarySha256` across machines. The summary hash is SHA-256 of compact sorted-key ASCII JSON for `summary` without a newline. With the supplied archive the expected values are `986569bc5a8a607c037fc23e1b43dad545b9938338c337072af718d2d0d2cd14` and `75e4ac306db72c79d772960b7d917763791cdcc19ea745a0e9ff6ec2eae22903`. The full JSON also carries digests of source reports. Independently measured timing fields in those source reports can change their digests.

## What is observed

The adapter uses the archive's declared modeled membership and its original retrospective sign convention solely for counting. Each scenario triple gives the raw, combined and point-only site counts. Each record contains reason totals shared by its scenarios. There is no recorded join from an individual reason to an individual site.

The reader checks nonnegative integer counts, ordering, duplicate JSON keys, retained and dropped totals, the raw and combined sign denominators, point-only totals and ledger digest. When supplied, it also validates matching sidecar ledgers, paired endpoint counts and site transitions, and available sidecar digests from the check file. The report hash is reported separately. The historical reason totals describe all retained sites across both signs.

## Counting within one record

Let `T` be its total retained site count and `k` the count for a chosen reason or disjoint union of reasons. The retained scenarios of one sign have positive capacities `d[1..n]`. Define `S = sum(d)` and `L = max(0, k - (T - S))`. Absent scenarios are excluded.

* `sites` counts slots of this sign carrying the chosen reasons. Its lower and upper bounds are `L` and `min(k,S)`.
* `any` counts scenarios having at least one such site. Fill the largest bins first until they contain `L` sites to obtain the minimum. Spreading one site per bin gives the maximum `min(k,n)`.
* `all` counts scenarios having only such sites. At most `T-k` bins can get an outside reason, so the minimum is `max(0,n-(T-k))`. The maximum is the number of smallest bins that can be completely filled from `k`.
* `inPureRecords` counts retained scenarios for which all keep reasons in the entire record lie in the chosen group. `singlePointInPureRecords` also requires exactly one combined site and one point-only site.

Extrema are individually attainable under the recorded capacity constraints. Sum bounds across records because their site assignments are independent. Recompute each union from its total count before bounding. Endpoints for different groups need not hold simultaneously. A reason limit is neither a count of correct dismissals nor a measure of how much an analysis change would improve quality. The original sign labels never select an action.

## Guarded historical result

The archive contains 13,592 modeled records with 49,362 labeled scenarios. The combined queue retained all 13,592 positives and 26,299 negatives. The negative scenarios include 25,404 single-site and 895 multisite observations. Of these, 21,477 fall in records with one retained reason and 4,822 in mixed records.

| Reason set | Negatives in pure records | Negative all-site bounds | Positive all-site bounds |
|---|---:|---:|---:|
| Result range, possible wrap and cast range | 9,783 | 10,473–11,239 | 5,798–6,418 |
| Unknown and expression shape | 6,899 | 7,269–8,142 | 3,359–4,246 |
| Index range, length range and array shape | 4,480 | 4,480–4,705 | 2,384–2,554 |
| Floating | 2,244 | 2,244 | 814 |
| Includes zero | 0 | 252–504 | 0–254 |
| Null | 0 | 0–60 | 41–101 |

The largest observed groups support further independent study of ordinary integer value ranges and branch correlations, then path-specific index and length relationships. The broad unknown and shape labels do not identify a particular missing semantic operation. More detailed prospective evidence would be needed to attribute them.

The point-only counterfactual loses every retained site of 25 positive and 439 negative scenarios. A further 16 positives and 69 negatives lose at least one site but stay represented. Of the 25 lost positives, 18 are in records with only the multi-site reason and seven with only the length-check reason. Those same records account for 43 of the 439 negative losses. The combined and point-only site totals differ by 856. The per-record differences match the two protective action counts in all 13,592 records, an aggregate identity that cannot establish per-site ground truth. There is no support here for removing the protections.

Both archived comparisons end at the same combined result. Relative to their respective earlier counts, retained negatives decline by 2,494 and 708. These differences must not be added.

## Validation limits

The synthetic scorecard test enumerates 9,421 possible token assignments over 696 capacity configurations with at most eight slots. It checks both extrema for all three quantities. Other tests cover mixed reasons, union bounds, strict record boundaries, source drift, invalid count shapes, duplicate keys, stale sidecars, paired deltas and stable summaries after renaming a student. These checks establish consistency of the accounting with this ledger schema. They do not validate individual source-level conclusions.
