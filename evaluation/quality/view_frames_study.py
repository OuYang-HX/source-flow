"""Drawing labels for roots, aliases and dependent frames, with no target execution."""
from collections import Counter
from hashlib import sha256
from pathlib import Path

from evaluation.cwe.replay import engine_digest
from . import (atlas, branch_probe, call_observations as calls, helper_local_cases,
               split_handle_cases as drawings, view_life_cards, view_owner_cards, whole_panel as panel)
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE/"results"/"view_frames"
QUEUE = "handle-state"
MODELS = {"owner-ended":416, "expired-view":825, "release-view":761, "release-borrowed":590,
          "release-invalid":763, "release-marked":244}
EXTRAS = {"expired-view":dict(refresh="refresh"), "release-marked":dict(clear="wipe"),
          "release-borrowed":dict(otherAcquire="loan"), "release-invalid":dict(otherAcquire="loan")}


def _render(card, check, lang):
    extras = EXTRAS.get(check, {})
    src, _, _ = drawings._render(lang, card, [v for k,v in extras.items() if k!="otherAcquire"])
    start = src.index(helper_local_cases._header(lang,"issue","v",True))
    end = src.index(helper_local_cases._header(lang,"retire","v",False))
    names = ["crop"] + (["loan"] if "otherAcquire" in extras else [])
    declarations = "".join(src[start:end].replace("issue(",x+"(") for x in names)
    src = src[:end] + declarations + src[end:]
    prefix, sep, tail = src.rpartition("color(x)")
    _check(sep, "expected a final marker")
    last = "retire(x)" if check.startswith("release-") else "color(x)"
    return prefix+last+tail, len(prefix.encode()), len((prefix+last).encode())


def tasks():
    groups = view_life_cards.cards() | view_owner_cards.cards()
    _check(set(groups)=={(m,s) for m in MODELS for s in ("calibration","heldout")}, "different models")
    rows = {}
    for (check,split),cards in groups.items():
        _check(Counter(x.expected for x in cards)==dict(present=2, absent=2, unknown=2),"different balance")
        for card in cards:
            guard = card.expected == "unknown"
            _check(not card.states if guard else len(card.states)==4 and all(type(x) is bool for x in card.states)
                   and any(card.states)==(card.expected=="present"), "inconsistent drawing labels")
            for lang,ext in drawings._EXTENSIONS.items():
                src,a,b = _render(card, check, lang)
                key = "-".join((lang, check, split, card.family))
                options = dict(model="views", check=check, acquire="issue", use="color", release="retire",
                               derive="crop", branches="zero-tests", **EXTRAS.get(check, {}))
                rows[key] = dict(id=key, language=lang, file="Sketch."+ext, source=src, model=check, split=split,
                                 fact="handle_state", start=a, end=b, family=card.family, expected=card.expected,
                                 group="protection" if guard else "regular", states=list(card.states), options=options)
    _check(len(rows)==len({c["source"] for c in rows.values()})==720, "changed or duplicate drawings")
    return rows


def register(rows):
    modules = (drawings, helper_local_cases, view_owner_cards, view_life_cards, panel, panel.question_panel,
               panel.metric, calls, calls.finite_positions, calls.operands_probe)
    paths = [Path(__file__), *(Path(m.__file__) for m in modules)]
    return dict(scripts={p.name:digest(p) for p in paths}, cases=atlas._hash(rows),
                selector=sha256(calls.SELECTOR).hexdigest(), models=MODELS)


def _trace(c, path):
    """Use explicit sets of descendant identities as an independent interpretation."""
    data = c["source"].encode()
    paths, old, closed, borrowed, painted = {}, set(), set(), set(), set()
    events = path["events"]
    if (events[-1]["sites"][0]["byteOffset"] != dict(start=c["start"], end=c["end"])
            or path["check"] != c["model"] or path["model"] != "views"):
        return False
    for i,event in enumerate(events):
        for point in event["sites"]:
            start,end = (point["byteOffset"][k] for k in ("start","end"))
            if not 0<=start<end<=len(data) or point["line"] != data[:start].count(b"\n")+1:
                return False
        idx,role = event["handle"],event["role"]
        if role in ("bind","lost"):
            continue
        name = data[start:end].decode().partition("(")[0]
        if name != c["options"].get(role):
            return False
        if name in ("issue","loan","crop"):
            if idx in paths:
                return False
            paths[idx] = (paths[event["parent"]] if name=="crop" else []) + [idx]
            if name=="loan":
                borrowed.add(idx)
        elif i!=len(events)-1:
            root = paths[idx][0]
            if name=="color":
                painted.add(root)
            elif name=="wipe":
                painted.discard(root)
            elif name=="refresh":
                old.update(k for k,v in paths.items() if v[0]==root and len(v)>1)
            elif name=="retire":
                closed.add(root)
            else:
                return False
    chain = paths[idx]
    root = chain[0]
    bad = {"owner-ended":root in closed, "expired-view":idx in old,
           "release-view":len(chain)>1, "release-borrowed":root in borrowed,
           "release-invalid":len(chain)>1 or root in borrowed or root in closed,
           "release-marked":root in painted}[c["model"]]
    return (path["selectedHandle"]==idx and path["selectedOwner"]==root and path["viewPath"]==chain
            and path["comparison"]==("present" if bad else "absent"))


def _witness(c, fact):
    if fact["inputs"]!=4 or fact["check"]!=c["model"] or len(fact["parameters"])!=2:
        return False
    seen = {}
    for p in fact["paths"]:
        if not _trace(c,p):
            return False
        rows = list(range(4))
        for test in p["tests"]:
            n = test["parameter"]
            if n not in (0,1):
                return False
            rows = [r for r in rows if (((r>>(1-n)) & 1 == 0)==test["equal"])==test["taken"]]
        if not rows or rows!=p["rows"] or seen.keys() & set(rows):
            return False
        seen.update(dict.fromkeys(rows,p["comparison"]=="present"))
    return (seen==dict(enumerate(c["states"])) and
            fact["disallowed"]==[i for i,b in enumerate(c["states"]) if b])


def layer(scores, rows):
    # Only the grammars explicitly named for each origin in the source catalogue.
    return _json([x for x in calls.layer(scores, rows, MODELS)
                  if x["language"]=="c" or x["language"]=="cpp" and x["cwe"] not in (590,761)])


def capture(folder):
    rows = tasks()
    packet,times = panel.collect(rows, QUEUE)
    scores = panel.score(packet, rows, MODELS, QUEUE, _witness)
    folder.mkdir(parents=True, exist_ok=False)
    (folder/"calls.yml").write_bytes(calls.SELECTOR)
    atlas._save(folder/"checks.json",dict(engine=engine_digest(), registration=register(rows),
                raw=branch_probe.save(folder/"replies.json.gz",packet), scores=atlas._hash(scores), timesNs=times))
    (folder/"layer.json").write_bytes(layer(scores, rows))


def observations(folder=ROOT):
    rows = tasks()
    x = read(folder/"checks.json")
    _check(register(rows)==x["registration"] and (folder/"calls.yml").read_bytes()==calls.SELECTOR, "different inputs")
    result = panel.score(branch_probe.load(folder/"replies.json.gz",x["raw"]),rows,MODELS,QUEUE,_witness)
    _check(x["scores"]==atlas._hash(result) and (folder/"layer.json").read_bytes()==layer(result,rows),
           "different measurements")
    return result


if __name__=="__main__":
    data = observations()
    for k in MODELS:
        print(k, dict(data[k]["total"]))
