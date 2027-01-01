"""A live set, a saved subset at the last mark and two independent hand-labelled panels."""
from collections import Counter

from . import (call_observations as calls, helper_local_cases, live_view_cards, prior_view_cards,
               site_trial, split_handle_cases as drawings, view_life_cards)
from .replay import _check
from .scaling import HERE

ROOT = HERE / "results" / "view_obligations"
MODELS = {"live-views": 1464, "prior-views": 1466}
RULES, QUEUE = calls.RULES, "handle-state"


def tasks():
    groups = live_view_cards.cards() | prior_view_cards.cards()
    _check(set(groups)=={(m,s) for m in MODELS for s in ("calibration","heldout")}, "different models")
    rows = {}
    for (check,split),cards in groups.items():
        _check(Counter(x.expected for x in cards)==dict(present=2,absent=2,unknown=2),"different balance")
        extra = dict(refresh="refresh", withdraw="erase")
        if check == "prior-views":
            extra["mark"] = "mark"
        options = dict(model="views", check=check, acquire="issue", use="color", release="retire",
                       derive="crop", branches="zero-tests", **extra)
        for card in cards:
            guard = card.expected=="unknown"
            _check(not card.states if guard else len(card.states)==4 and all(type(x) is bool for x in card.states)
                   and any(card.states)==(card.expected=="present"), "inconsistent drawing labels")
            for lang,ext in drawings._EXTENSIONS.items():
                src,_,_ = drawings._render(lang, card, extra.values())
                start = src.index(helper_local_cases._header(lang,"issue","v",True))
                end = src.index(helper_local_cases._header(lang,"retire","v",False))
                src = src[:end] + src[start:end].replace("issue(","crop(") + src[end:]
                pos = src.encode().rindex(b"color(x)")
                key = "-".join((lang, check, split, card.family))
                rows[key] = dict(id=key,language=lang,file="Sketch."+ext,source=src,model=check,split=split,
                                 fact="handle_state",start=pos,end=pos+8,family=card.family,expected=card.expected,
                                 group="protection" if guard else "regular",states=list(card.states),options=options)
    _check(len(rows)==len({c["source"] for c in rows.values()})==240, "changed or duplicate drawings")
    return rows


def _trace(c, path):
    raw = c["source"].encode()
    events = path["events"]
    if (events[-1]["sites"][0]["byteOffset"] != dict(start=c["start"],end=c["end"])
            or path["check"]!=c["model"] or path["model"]!="views"):
        return False
    root, active, saved, birth, marks = {}, {}, {}, {}, {}
    for i,e in enumerate(events):
        for point in e["sites"]:
            a,b = (point["byteOffset"][k] for k in ("start","end"))
            if not 0<=a<b<=len(raw) or point["line"]!=raw[:a].count(b"\n")+1:
                return False
        idx,role = e["handle"],e["role"]
        if role in ("bind","lost"):
            continue
        name = raw[a:b].decode().partition("(")[0]
        if name != c["options"].get(role):
            return False
        if name=="issue":
            root[idx] = idx
            active[idx] = set()
        elif name=="crop":
            r = root[idx] = root[e["parent"]]
            active[r].add(idx)
            birth[idx] = i
        elif name=="mark":
            saved[idx] = active[idx].copy()
            marks[idx] = i
        elif name=="erase":
            active[root[idx]].remove(idx)
        elif name=="refresh":
            active[idx].clear()
        elif name=="retire":
            del active[idx]
        elif name!="color":
            return False
    pending = sorted(active[idx] & saved.get(idx,active[idx]))
    return (path["selectedHandle"]==idx==path["selectedOwner"] and path["viewPath"]==[idx]
            and path["liveViews"]==sorted(active[idx]) and path["pendingViews"]==pending
            and (c["model"]=="live-views" or path["markEvent"]==marks[idx])
            and (not pending or path["witnessEvent"]==birth[pending[0]])
            and path["comparison"]==("present" if pending else "absent"))


def witness(c, f):
    if f["inputs"]!=4 or f["check"]!=c["model"] or len(f["parameters"])!=2:
        return False
    seen = {}
    for p in f["paths"]:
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
    return (seen==dict(enumerate(c["states"])) and f["disallowed"]==[i for i,b in enumerate(c["states"]) if b])


trial = site_trial.Trial(script=__file__, dependencies=(live_view_cards,prior_view_cards,drawings,helper_local_cases,
                         view_life_cards,calls,calls.operands_probe), models=MODELS, rules=RULES, prefix="call",
                         queue=QUEUE, tasks=tasks, witness=witness, root=ROOT)
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__=="__main__":
    trial.main()
