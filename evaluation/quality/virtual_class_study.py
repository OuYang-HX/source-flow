"""Compare C++ whole-class questions with independent classroom labels."""
import json

from . import site_trial, virtual_class_cards as deck
from .replay import _check, _json
from .scaling import HERE

ROOT = HERE / "results" / "virtual_class"
MODELS = {"concreteBases": 1055, "parentDestructor": 1079, "virtualDestructor": 1087}
RULES = {"class-cpp": "class_specifier"}
QUEUE = "class-hierarchy"


def tasks():
    rows = {}
    for split, group in deck.cards().items():
        for title, model, expected, source in group:
            key = split+"-"+title
            a = source.index("class Pick")
            b = source.index("};", a)+1
            _check(model in MODELS and source.isascii() and source.count("class Pick")==1
                   and expected in ("present", "absent", "unknown") and key not in rows, "bad card")
            rows[key] = dict(id=key, model=model, language="cpp", file="Page.cpp", source=source,
                             start=a, end=b, fact="class_hierarchy", options=dict(model=model),
                             expected=expected, split=split, group="protection" if expected=="unknown" else "regular")
    _check(len(rows)==len({r["source"] for r in rows.values()})==30, "duplicate exercise")
    return rows


def _witness(c, f):
    return (f["model"]==c["model"] and f["site"]["byteOffset"]==dict(start=c["start"], end=c["end"])
            and f["classes"][f["selection"]]["declaration"]==f["site"]
            and type(f["virtualDestructor"]) is bool and type(f["polymorphic"]) is bool
            and type(f["concreteBases"]) is int and type(f["children"]) is int)


class Trial(site_trial.Trial):
    def layer(self, scores):
        return _json([dict(row, previous="pair") for row in json.loads(super().layer(scores))])


trial = Trial(script=__file__, dependencies=(deck,), models=MODELS, rules=RULES, prefix="class",
              queue=QUEUE, tasks=tasks, witness=_witness, root=ROOT)
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__ == "__main__":
    trial.main()
