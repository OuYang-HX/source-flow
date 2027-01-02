# Complete captions across eleven syntaxes

The [predeclared design](caption_window_plan.md) requires the complete original caption. [Independent lengths](caption_window_cards.py) are checked by a [separate reference](caption_window_study.py). All regular endpoints are valid scalar boundaries. Boundary splitting and unsupported operations have separate [unit tests](../../tests/test_text_windows.py).

| Split | Shorter, kept | Complete, deferred | Unresolved, kept | Incorrect labelled outcomes |
| --- | ---: | ---: | ---: | ---: |
| Calibration | 22 | 22 | 11 | 0 |
| Held out | 22 | 22 | 11 | 0 |

Linux and Windows returned identical [scores](results/caption_window/checks.json). All 110 marked observations were reached. The queue kept 66 of them and all 92 unlabelled candidates, or 158 of 202 overall. Use `python -m unittest tests.test_caption_window_study` to replay the [saved replies](results/caption_window/replies.json.gz).

The eleven CWE-222 cells record only loss of units under an explicit retention requirement. The evidence makes no claim about the importance of the removed content or errors in real projects.
