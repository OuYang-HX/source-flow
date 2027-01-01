"""Frozen affine drawing questions rendered into ten small, inert source languages."""
from collections import Counter

from . import call_observations as calls, helper_local_cases as syntax, mural_cards, stripe_cards
from .replay import _check
from .scaling import HERE
from .site_trial import Trial

ROOT = HERE / "results" / "inequalities"
MODELS = dict(sample=125, past=126, before=127, under=124, stamp=787, fit=120, mirror=806, quota=789)
# Each row is w_0, ..., w_n-1, constant and tests w dot arguments + constant >= 0.
FORMS = dict(sample=[[1, -1, 0, 0], [-1, 0, 1, -1]], past=[[-1, 1, -1]],
             before=[[1, 1, -1, 0]], under=[[1, -1, 0]],
             stamp=[[1, 0, -1, 0, 0], [0, 1, 0, 0, -1], [-1, -1, 0, 1, 0]],
             fit=[[-1, -1, 1, 0]], mirror=[[-2, 1, -1, 0]], quota=[[-3, -1, 16]])
QUEUE = "argument-relation"


def _render(lang, card):
    indent = "    " if lang == "java" else ""
    suffix = "" if lang in ("go", "python") else ";"
    lines = [("#" if lang == "python" else "//") + " 画室"]
    if lang == "go":
        lines.append("package studio")
    if lang == "java":
        lines.append("class Studio {")

    def method(name, params, body, returns=False):
        lines.append(indent + syntax._header(lang, name, params, returns))
        if body:
            lines.append(indent + "    " + body + suffix)
        if lang != "python":
            lines.append(indent + "}")
        lines.append("")

    args = list(card["args"])
    method("draw", " ".join("abcd"[:len(args)]), "pass" if lang == "python" else "")
    if card["split"] == "heldout":
        method("tone", "shade", "return shade", True)
        args[0] = "tone(" + args[0] + ")"
    call = "draw(" + ", ".join(args) + ")"
    method("paint", "x y", call)
    if lang == "java":
        lines.append("}")
    src = "\n".join(lines) + "\n"
    pos = src.encode().rindex(call.encode())
    return src, pos, pos+len(call.encode())


def tasks():
    cards = stripe_cards.cards() + mural_cards.cards()
    _check(len(cards) == len({tuple(c["args"]) for c in cards}) == 80, "changed or duplicate expressions")
    rows = {}
    for card in cards:
        model, margins = card["model"], card["margins"]
        options = dict(model="linear", minParameter=1, maxParameter=4, forms=FORMS[model])
        for lang, ext in syntax._EXTENSIONS.items():
            key = "-".join((lang, model, card["family"]))
            source, start, end = _render(lang, card)
            rows[key] = dict(card, id=key, language=lang, file="Studio."+ext, source=source, start=start, end=end,
                             group="protection" if margins is None else "regular", fact="argument_relation",
                             expected="unknown" if margins is None else "present" if min(margins) < 0 else "absent",
                             options=options)
    _check(Counter(c["model"] for c in rows.values()) == dict.fromkeys(MODELS, 100), "changed denominator")
    return rows


def _witness(c, f):
    if c["margins"] is None:
        return False
    values = [v >= 0 for v in c["margins"]]
    return (f["model"] == "linear" and f["callerCases"] == 1 and f["tests"] == [values]
            and len(f["roots"]) == len(c["args"]) and f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and (c["model"] != "quota" or f["openParameters"] > 0))


def _additional(rows, packet):
    # Re-evaluate the exact same conditions after dropping all cross-argument correlation.
    results = {s: Counter() for s in ("calibration", "heldout")}
    for key, saved in packet["answers"].items():
        c = rows[key]
        if c["margins"] is None:
            continue
        f = saved["report"]["items"][0]["after"]["facts"][c["fact"]]
        sent = not f["complete"] or not all(f["independentTests"])
        correct = c["expected"] == "present"
        group = results[c["split"]]
        group["tp" if sent and correct else "fn" if correct else "fp" if sent else "tn"] += 1
    return results


def _include(row):
    # Restrict catalog links to explicitly named languages in the pinned mapping.
    return row["language"] in ("c", "cpp") or (row["language"] == "go" and row["cwe"] == 125)


TRIAL = Trial(script=__file__, dependencies=(calls, syntax, mural_cards, stripe_cards), models=MODELS,
              rules=calls.RULES, prefix="call", queue=QUEUE, tasks=tasks, witness=_witness, root=ROOT,
              include=_include, extra=_additional)
observations = TRIAL.observations

if __name__ == "__main__":
    TRIAL.main()
