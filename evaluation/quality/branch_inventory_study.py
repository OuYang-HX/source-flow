"""Compare one whole-call selection with and without finite branch partitions."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from . import (atlas, branch_probe, call_observations as calls, finite_positions,
               split_handle_cases as drawing, split_handles_study as base,
               helper_local_cases, whole_panel as panel, branch_studio_cards, branch_token_cards)
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE/"results"/"branch_inventory"
CLOSE = ("wrong-family", "double-release", "uncleared-release")
MODELS = (*CLOSE, "released-use", "lost-reference", "outstanding-end", "peak-cost")
EXTRA = {"wrong-family": dict(otherAcquire="mix", otherRelease="drain"),
         "uncleared-release": dict(clear="wipe"), "peak-cost": dict(maximum=10)}


def _render(lang, card, mode):
    markers = {"wrong-family": ("drain",), "uncleared-release": ("wipe",)}.get(mode, ())
    source, _, _ = drawing._render(lang, card, markers)
    if mode == "wrong-family":
        # Both suppliers have the same body and type in every grammar.
        start = source.index(helper_local_cases._header(lang, "issue", "v", True))
        end = source.index(helper_local_cases._header(lang, "retire", "v", False))
        source = source[:end] + source[start:end].replace("issue(", "mix(") + source[end:]
    terminal = "retire(x)" if mode in CLOSE else "color(x)"
    head, sep, tail = source.rpartition("color(x)")
    _check(sep and terminal not in tail, "missing final observation")
    return head + terminal + tail, len(head.encode()), len((head + terminal).encode())


def tasks():
    rows = {}
    groups = branch_studio_cards.cards() | branch_token_cards.cards()
    _check(set(groups) == {(m, s) for m in MODELS for s in ("calibration", "heldout")}, "wrong inventory")
    for (mode, split), cards in groups.items():
        _check(Counter(c.expected for c in cards) == {"absent":2, "present":2, "unknown":2},
               "different group sizes")
        for card in cards:
            unknown = card.expected == "unknown"
            _check(not card.states if unknown else
                   len(card.states) == 4 and all(type(x) is bool for x in card.states)
                   and any(card.states) == (card.expected == "present"), "invalid truth rows")
            for lang, ext in drawing._EXTENSIONS.items():
                source, start, end = _render(lang, card, mode)
                key = f"{lang}-{mode}-{split}-{card.family}"
                options = dict(model=mode, acquire="issue", release="retire", use="color",
                               branches="zero-tests", **EXTRA.get(mode, {}))
                rows[key] = dict(id=key, model=mode, language=lang, split=split, family=card.family,
                                 group="protection" if unknown else "regular", fact="handle_state",
                                 source=source, file="Sketch."+ext, start=start, end=end,
                                 options=options, expected=card.expected, states=list(card.states))
    _check(len(rows) == len({c["source"] for c in rows.values()}) == 840, "lost or repeated source")
    return rows


def register(rows):
    modules = (branch_studio_cards, branch_token_cards, drawing, base, helper_local_cases,
               panel, panel.question_panel, panel.metric, calls, finite_positions, calls.operands_probe)
    scripts = [Path(__file__), *(Path(m.__file__) for m in modules)]
    return dict(cases=atlas._hash(rows), scripts={p.name:digest(p) for p in scripts},
                selector=sha256(calls.SELECTOR).hexdigest())


def _check_events(c, part):
    text, mode = c["source"].encode(), c["model"]
    events, selected = part["events"], part["selectedHandle"]
    if not events or events[-1]["handle"] != selected or mode != part["model"]:
        return False
    if events[-1]["sites"][0]["byteOffset"] != dict(start=c["start"], end=c["end"]):
        return False
    suppliers, done, due, writes = {}, set(), {}, set()
    lost, peak = False, 0
    for i, event in enumerate(events):
        idx, role = event["handle"], event["role"]
        for site in event["sites"]:
            a,b = (site["byteOffset"][x] for x in ("start","end"))
            if not 0 <= a < b <= len(text) or site["line"] != text[:a].count(b"\n")+1:
                return False
        if role in ("bind","lost"):
            lost |= role == "lost"
            continue
        name,_,arg = text[a:b-1].decode().partition("(")
        if name != c["options"].get(role):
            return False
        if name in ("issue","mix"):
            if idx in suppliers:
                return False
            suppliers[idx] = name
            due[idx] = int(arg)
            peak = max(peak,sum(due.values()))
            if mode == "peak-cost" and ("units" in event or event.get("overBudget") is not (sum(due.values()) > 10)):
                return False
        elif idx not in suppliers:
            return False
        elif i != len(events)-1:
            if name == "color":
                writes.add(idx)
            elif name == "wipe":
                writes.discard(idx)
            else:
                done.add(idx)
                due.pop(idx, None)
    if mode == "peak-cost" and (part.get("amountsHidden") is not True or
                                {"current","peak","maximum"}.intersection(part)):
        return False
    expected = {"double-release": selected in done, "released-use": selected in done,
                "lost-reference": lost, "wrong-family": suppliers[selected] == "mix",
                "uncleared-release": selected in writes, "outstanding-end": bool(due),
                "peak-cost": peak > 10}[mode]
    return part["comparison"] == ("present" if expected else "absent")


def _witness(c, fact):
    if fact["inputs"] != 4 or len(fact["parameters"]) != 2 or fact["branches"] != "zero-tests":
        return False
    seen = {}
    for part in fact["paths"]:
        if not _check_events(c, part):
            return False
        rows = list(range(4))
        for test in part["tests"]:
            p = test["parameter"]
            if p not in (0,1):
                return False
            rows = [i for i in rows if (((i >> (1-p)) & 1 == 0) == test["equal"]) == test["taken"]]
        if not rows or rows != part["rows"] or seen.keys() & set(rows):
            return False
        seen.update(dict.fromkeys(rows, part["comparison"] == "present"))
    return (seen == dict(enumerate(c["states"])) and
            fact["disallowed"] == [i for i,x in enumerate(c["states"]) if x])


def score(rows, packet):
    scores = panel.score(packet, rows, MODELS, base.QUEUE, _witness)
    old = panel.score(dict(hits=packet["hits"], answers=packet["previous"]),
                      rows, MODELS, base.QUEUE, _check_events)
    for name in MODELS:
        scores[name]["previous"] = old[name]["total"]
    return scores


def capture(folder):
    rows, times = tasks(), Counter()
    files = calls.population(rows)
    start = perf_counter_ns()
    hits = finite_positions.collect(files, calls.RULES)
    times["locate"] = perf_counter_ns()-start
    _, reached = finite_positions.account(files, calls.RULES, hits)
    packet = dict(hits=hits, previous={}, answers={})
    for i,(key,c) in enumerate(rows.items()):
        if key in reached:
            for new in ((True,False) if i%2 else (False,True)):
                packet["answers" if new else "previous"][key] = base._one(c, new, times)
    scores = score(rows, packet)
    folder.mkdir(parents=True, exist_ok=False)
    (folder/"calls.yml").write_bytes(calls.SELECTOR)
    atlas._save(folder/"checks.json", dict(engine=engine_digest(), registration=register(rows), timesNs=times,
                raw=branch_probe.save(folder/"replies.json.gz",packet), scores=atlas._hash(scores)))


def observations(folder=ROOT):
    rows, checks = tasks(), read(folder/"checks.json")
    _check(register(rows) == checks["registration"] and (folder/"calls.yml").read_bytes() == calls.SELECTOR,
           "different registration")
    result = score(rows, branch_probe.load(folder/"replies.json.gz",checks["raw"]))
    _check(atlas._hash(result)==checks["scores"], "score drift")
    return result


if __name__ == "__main__":
    data = observations()
    print(data["scan"])
    for name in MODELS:
        print(name, dict(data[name]["total"]))
