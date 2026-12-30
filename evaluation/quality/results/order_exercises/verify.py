"""Second, post-registration cross-check of archived measurements. Standard library only."""
from collections import Counter
from functools import lru_cache
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import gzip
import json

from evaluation.quality import order_exercises as panel


ENGINE = "aa54cb77aaf3309c4d4dad389d97ccdd45418a6f28ad4c189cdd52b7374b6f9b"
REGISTRATION = "1015cb781f36d38316b31c6517f837d6f9664afc3dee5791d80202486de06ea8"
ROOT = Path(__file__).resolve().parent


def check(test, name):
    if not test:
        raise ValueError("inconsistent " + name)


def digest(b):
    return sha256(b).hexdigest()


def _held_at(initial, lane, actions):
    slots = {i+1 for i,s in enumerate(initial) if s == lane}
    out = [frozenset(slots)]
    for event in actions:
        if event > 0:
            check(event not in slots, "double acquisition")
            slots.add(event)
        elif event < 0:
            check(-event in slots, "return without possession")
            slots.remove(-event)
        out.append(frozenset(slots))
    return out


@lru_cache(maxsize=64)
def words(initial, actions, selected, end):
    """All full order-preserving shuffles, cut at the first inconsistent prefix.

    Each local prefix fixes a holding set. Their intersection must stay empty.
    A legal word is terminal iff no one-letter extension is in the legal set.
    """
    n, m = map(len, actions)
    check(max(n, m) <= 7, "registered word limit")
    holdings = [_held_at(initial, i+1, actions[i]) for i in (0, 1)]
    valid = {(): (0, 0, "unobserved")}
    for indices in combinations(range(n+m), n):
        left, right, first = 0, 0, []
        word = ()
        for i in range(n+m):
            lane = 1 if i in indices else 2
            if (left, right)[lane-1] == selected[lane-1]:
                first.append(lane)
            left += lane == 1
            right += lane == 2
            if holdings[0][left] & holdings[1][right]:
                break
            word += (lane,)
            order = "unobserved" if len(first) != 2 else "before" if first == [1,2] else "after"
            valid[word] = left, right, order

    edges, terminal, pending, shared = set(), set(), set(), set()
    observations = {}
    for w, point in valid.items():
        left, right, order = point
        active = {i+1 for i in (0,1) if point[i] < len(actions[i])}
        enabled = {k for k in active if w+(k,) in valid}
        busy = active-enabled
        if not enabled:
            terminal.add(w)
        elif busy:
            pending.add(w)
        if end and all(selected[i] < point[i] <= end[i] for i in (0,1)):
            shared.add(w)
        current = [holdings[0][left], holdings[1][right]]
        owners = [sum(j+1 for j in (0,1) if token in current[j]) for token in range(1,len(initial)+1)]
        for lane in busy:
            token = actions[lane-1][point[lane-1]]
            check(token > 0 and owners[token-1] == 3-lane, "wait on peer")
        for lane in enabled:
            edges.add((point, valid[w+(lane,)]))
        observations[w] = dict(schedule=list(w), progress=[left,right], blocked=sorted(busy),
                               owners=owners, order=order)
    return valid, edges, terminal, pending, shared, observations


def _index(written, selected):
    return written.index({k:selected[k] for k in ("start","end")})


def audit_question(q, y, raw, detail):
    fact = raw["facts"]["interleavings"]
    check(raw["file"] == q["file"] and raw["byteOffset"] == q["site"], "selected location")
    check(detail["aligned"], "transport alignment")
    if y["group"] == "unsupported":
        check(detail["status"] == "guarded" and not fact["complete"] and fact["reasons"], "guard")
        return Counter(guarded=1)
    check(fact["complete"] is True and not fact["reasons"], "supported fact")
    start = tuple(_index(s, a) for s,a in zip(q["sites"], (q["site"],q["contract"]["peer"]), strict=True))
    end = tuple(_index(s, a) for s,a in zip(q["sites"], q["board"]["closing"], strict=True)) if "board" in q else ()
    actions = tuple(tuple(event["action"] for event in lane) for lane in fact["lanes"])
    initial = tuple(fact["initial"])
    check(initial == tuple(q["contract"]["initial"]), "initial tickets")
    for i, lane in enumerate(fact["lanes"]):
        file = q["file"] if i == 0 else q["contract"]["peer"]["file"]
        check(lane[start[i]] == fact["target" if not i else "peer"], "lane anchor")
        for event, span, slot in zip(lane,q["sites"][i],q["contract"]["lanes"][i],strict=True):
            check(event["file"]==file and event["byteOffset"]==span and event["action"]==slot["action"], "event")
    valid, edges, terminal, pending, shared, observations = words(initial, actions, start, end)
    check(len(set(valid.values())) == fact["states"] and len(edges) == fact["transitions"], "graph")
    check(len(valid) == y["book"]["paths"]["prefixes"] and
          len(terminal) == y["book"]["paths"]["maximal"], "enumerated path count")
    received = set()
    waiters = []
    for field, kind in (("witnesses", terminal), ("waiting", pending)):
        for witness in fact[field]:
            seq = tuple(witness["schedule"])
            check(seq in kind and observations[seq] == witness, "replayed maximal or temporary prefix")
            if field == "witnesses":
                received.add(valid[seq])
            else:
                waiters.extend(witness["blocked"])
    check(received == {valid[w] for w in terminal} and len(received)==len(fact["witnesses"]), "maximal cells")
    check(sorted(waiters)==sorted({k for w in pending for k in observations[w]["blocked"]}), "temporary waits")
    totals = Counter(terminals=len(received), temporary=len(waiters))
    if y["group"] == "premise":
        check(detail["value"] is None, "premise control")
        totals["unlabelledPremises"] += 1
    elif y["cwe"] == 833:
        mutual = {w for w in terminal if observations[w]["blocked"] == [1,2]}
        check(bool(mutual) == detail["value"] == y["changed"], "two unfinished waiting lanes")
        check(len(mutual) == y["book"]["paths"].get("mutual",0), "mutual ending count")
        if mutual:
            check(tuple(detail["trace"]["mutual"]["schedule"]) in mutual, "mutual witness")
        totals["mutual"] += bool(mutual)
        totals["oneFinished"] += sum(len(w["blocked"]) == 1 for w in fact["witnesses"])
    else:
        check(bool(shared) == y["changed"] == detail["value"], "board intervals")
        if shared:
            trace = detail["trace"]["overlap"]
            check(tuple(trace["prefix"]) in shared and any(trace["schedule"] == w["schedule"]
                  for w in fact["witnesses"]), "overlap inside returned proof")
            check(trace["schedule"][:len(trace["prefix"])]==trace["prefix"] and
                  all(not k for lane in actions for k in lane), "no synchronization attempt")
            totals["overlap"] += 1
        else:
            common = set(range(1,len(initial)+1))
            for i in (0,1):
                held = _held_at(initial, i+1, actions[i])
                for p in range(start[i], end[i]+2):
                    common.intersection_update(held[p])
            check(common and not shared and waiters, "exclusive ticket over both complete intervals")
            totals["exclusive"] += 1
    return totals


def verify_lock(registered):
    lock = ROOT/"registration"/"locked.sha256"
    check(digest(lock.read_bytes()) == REGISTRATION, "registration digest")
    for line in lock.read_text(encoding="ascii").splitlines():
        want, name = line.split("  ")
        if name.startswith("private/frozen/"):
            raw = panel._raw(registered[Path(name).stem])
        elif name == "private/mock.txt":
            raw = (lock.parent/"mock.txt").read_bytes()
        else:
            raw = (ROOT.parents[3]/name).read_bytes()
        check(digest(raw)==want, name)


def audit(data, questions, labels, cases):
    check(data["engine"]==ENGINE and not data["changes"], "engine or repeated query")
    check(panel._hash(data["hits"])==data["hitDigest"] and
          panel._hash(data["replies"])==data["replyDigest"], "hit or reply digest")
    check(data["hits"].keys() == cases.keys(), "files")
    totals = Counter()
    for name, (_, text, required) in cases.items():
        wanted, found = set(map(tuple, required)), set(map(tuple, data["hits"][name]))
        check(wanted <= found and len(found-wanted)==1, "required and unlabelled positions")
        (_, lo, hi), = found-wanted
        check(lo > max(span[2] for span in required) and text.encode()[lo:hi].endswith(b"()"),
              "separate preview event")
        totals.update(required=len(wanted), unlabelled=1)
    for q, y in zip(questions, labels, strict=True):
        key = q["id"]
        totals.update(audit_question(q,y,data["replies"][key],data["report"]["details"][key]))
    return dict(totals)


def main():
    q, y = panel.freeze()
    cases, members = panel.population(q)
    verify_lock(dict(queries=q,labels=y,population=cases,membership=members,
                     syntax=panel.SELECTORS,registration=panel.preregistration()))
    info = json.loads((ROOT/"history.json").read_bytes())
    records = []
    for direction in ("forward","reverse"):
        name = direction+".json.gz"
        blob = (ROOT/name).read_bytes()
        raw = gzip.decompress(blob)
        saved = info["measurements"][name]
        check(digest(blob)==saved["compressedSha256"] and digest(raw)==saved["rawSha256"], name)
        data = json.loads(raw)
        check(data["reverse"] == (direction=="reverse"), "direction")
        totals = audit(data,q,y,cases)
        check(totals == info["secondCheck"], "word audit totals")
        print(direction, json.dumps(totals, sort_keys=True))
        records.append(data)
    for k in ("replies","hits","additions","manifest","report","changes"):
        check(panel._raw(records[0][k]) == panel._raw(records[1][k]), k+" order")
    check(records[0]["additions"] == json.loads((ROOT/"additions.json").read_bytes()), "export")
    print("registered inputs and both query orders agree")


if __name__ == "__main__":
    main()
