"""Check outcome masks without removing any unlabelled calls or guards."""
from collections import Counter

from . import call_observations as calls, helper_local_cases, twin_observations, twin_values
from .replay import _check
from .scaling import HERE
from .site_trial import Trial

ROOT = HERE / "results" / "twins"
MODELS = {"values": None, "observations": None}
QUEUE = "argument-dependency"


def tasks():
    result = {}
    for name, cards in (("observations", twin_observations), ("values", twin_values)):
        for c in cards.cases():
            options = dict(entry="sketch", inputMask=1, outputMask=1, conditions="outcomes")
            group = "protection" if c["expected"] == "unknown" else "regular"
            result[c["id"]] = dict(c, group=group, model=name, fact="argument_dependency", options=options)
    _check(len(result) == 240, "changed outcome panel")
    return result


def _witness(c, f):
    return (f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and f["conditions"] == "outcomes" and len(f["structuralDependencies"]) == 1
            and not f["dependencies"][0] & ~f["structuralDependencies"][0]
            and bool(f["equivalentValues"]) == c.get("merged", False)
            and ("pairedObservation" in f) == c.get("paired", False))


def _structural(rows, packet):
    counts = Counter()
    for k, c in rows.items():
        if k not in packet["answers"] or c["group"] != "regular":
            continue
        f = packet["answers"][k]["report"]["items"][0]["after"]["facts"][c["fact"]]
        selected = not f["complete"] or f["structuralDependencies"][0] & 1
        positive = c["expected"] == "present"
        counts["tp" if positive and selected else "fn" if positive else "fp" if selected else "tn"] += 1
    return counts


TRIAL = Trial(script=__file__, dependencies=(calls, helper_local_cases, twin_observations, twin_values),
              models=MODELS, rules=calls.RULES, prefix="call", queue=QUEUE, tasks=tasks, witness=_witness,
              root=ROOT, include=lambda row: False, extra=_structural)
observations = TRIAL.observations

if __name__ == "__main__":
    TRIAL.main()
