# Relative positions on two drawing strips

The [frozen plan](strip_origins_plan.md) covers one requirement of CWE-469. [Hand-labelled inputs](strip_origins_cards.py) use two equal-looking arrays. An [independent reference](strip_origins_study.py) tracks symbolic array identifiers and element offsets. It checks the full observation span, number of arriving input classes, number with distinct origins and the review outcome. No native snippet runs and no cross-array difference is computed.

| Split | Distinct origins, retained | Same origin, deferred | Unresolved, retained | Incorrect labelled outcomes |
| --- | ---: | ---: | ---: | ---: |
| Calibration | 8 | 8 | 4 | 0 |
| Held out | 8 | 8 | 4 | 0 |

Linux and Windows returned identical [scores](results/strip_origins/checks.json). All 40 marked observations were reached. The queue retained 24 of those and all 8 unlabelled candidates, or 32 of 48 overall. Replay [stored replies](results/strip_origins/replies.json.gz) with `python -m unittest tests.test_strip_origins_study`.

These two syntax cells test same-array provenance only. The exercise makes no claim about how a result is used, actual addresses or defects in real software. [Unit tests](../../tests/test_position_selection.py) also exercise independent expression selection and two-position handoffs.
