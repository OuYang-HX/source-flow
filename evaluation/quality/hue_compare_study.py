"""Compare complete drawing predicates with one explicit hue rule."""
from collections import Counter

from . import hue_compare_cards, site_trial, tone_condition_study as tone
from .replay import _check
from .scaling import HERE


ROOT = HERE / "results" / "hue_compare"
MODELS = {"comparison": 697}
RULES = tone.RULES


def tasks():
    rows, counts = {}, Counter()
    for split, cards in hue_compare_cards.cards().items():
        for name, expr, hand in cards:
            label = "unknown"
            yes = mismatches = None
            if hand is not None:
                yes, mismatches = hand
                actual = {x for x in range(-12, 16) if tone.evaluate(expr, x)}
                reference = set(range(-12, 5))
                _check(hand == (len(actual), len(actual ^ reference)), "wrong hue count " + name)
                label = "present" if mismatches else "absent"
            counts[split, label] += 1
            for lang, (ext, _) in tone.HEADS.items():
                source, start, end = tone.render(lang, expr)
                key = "-".join(("comparison", split, name, lang))
                options = dict(property="differs", operator="<", threshold=5,
                               minParameter=-12, maxParameter=15)
                if lang == "sql":
                    options["column"] = "x"
                rows[key] = dict(id=key, file="Tone." + ext, language=lang, source=source,
                                 start=start, end=end, model="comparison", split=split,
                                 fact="condition_state", options=options, expected=label,
                                 yes=yes, mismatches=mismatches,
                                 group="regular" if hand is not None else "protection")
    _check(counts == {(split, label): n for split in ("calibration", "heldout")
                      for label, n in (("present", 4), ("absent", 4), ("unknown", 2))},
           "changed hue inventory")
    _check(len(rows) == len({(r["language"], r["source"]) for r in rows.values()}) == 220,
           "repeated hue example")
    return rows


def witness(c, f):
    return (f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and f["reached"] == 28 and f["trueCount"] == c["yes"]
            and f["falseCount"] == 28 - c["yes"] and f["unknownCount"] == 0
            and f["mismatches"] == c["mismatches"] and f["comparison"] == c["expected"])


trial = site_trial.Trial(script=__file__, dependencies=(hue_compare_cards, tone),
                         models=MODELS, rules=RULES, prefix="site", queue="condition-state",
                         tasks=tasks, witness=witness, root=ROOT)
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__ == "__main__":
    trial.main()
