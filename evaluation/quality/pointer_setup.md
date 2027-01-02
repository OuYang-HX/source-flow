# A local pointer before use as a drawing argument

A direct address assignment or a null pointer assignment initializes the local. Only unwritten arrivals count as missing. Neither the exercise nor the analyzer dereferences the pointer. The [plan](pointer_setup_plan.md), [hand counts](pointer_setup_cards.py) and [independent reference](pointer_setup_study.py) were fixed before the implementation. Review uses the [whole call positions](results/pointer_setup/positions.yml).

| Split | Missing, kept | Requirement met, deferred | Unresolved, kept | Incorrect labelled outcomes |
| --- | ---: | ---: | ---: | ---: |
| Calibration | 6 | 6 | 2 | 0 |
| Held out | 6 | 6 | 2 | 0 |

Linux and Windows agreed on [the recorded scores](results/pointer_setup/checks.json). The queue keeps 20 of 32 candidates including all 4 unlabelled positions. Replay [the evidence](results/pointer_setup/replies.json.gz) with `python -m unittest tests.test_pointer_setup_study`.

This records only the local initialization prerequisite of CWE-824 in C and C++. The snippets are source-only exercises. No runtime consequence, compiler acceptance or real-world accuracy is inferred.
