# Optional values across direct caller routes

The [frozen specification](brush_callers_plan.md) and [hand counts](brush_callers_cards.py) cover direct and relayed calls in the same file. An [independent reference](brush_callers_study.py) checks each entry separately. The whole observer call is selected in the callee.

| Split | Missing, kept | Present on all arrivals, deferred | Opaque, kept | Incorrect labelled outcomes |
| --- | ---: | ---: | ---: | ---: |
| Calibration | 20 | 20 | 10 | 0 |
| Held out | 20 | 20 | 10 | 0 |

All 100 observed calls were located. Both systems agree on [the recorded scores](results/brush_callers/checks.json). The combined queue keeps 500 of 540 candidates including all 440 unlabelled calls and every opaque transformation. The [captured replies](results/brush_callers/replies.json.gz) can be reviewed offline with `python -m unittest tests.test_brush_callers_study`.

This supplement contributes no new cells. It concerns the optional argument condition already recorded for CWE-690. [Cross-file examples](../../tests/test_optional_callers_snapshot.py) check the separate snapshot option. These results give no evidence of an actual dereference or population-level accuracy.
