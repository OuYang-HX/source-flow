"""Two finite brush routines. Positions, token actions and resource premises are supplied.

The registration and mathematical reference require only the Python standard library.
Only the explicit transport and observation commands load external tools.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import dataclass
import gzip
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns


NAMES = {
    833: "two-active-brush-lanes-mutually-waiting-for-held-pigment-tickets",
    820: "shared-exclusive-board-intervals-no-synchronization-with-overlap-witness",
}
_EXT = ("java", "py", "js", "ts", "tsx", "ets", "go", "rs", "c", "cpp")
SELECTORS = {
    "stroke-" + ext: {"java": "method_invocation", "py": "call"}.get(ext, "call_expression")
    for ext in _EXT
}


def _raw(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def _hash(obj):
    return sha256(_raw(obj)).hexdigest()


def _check(ok, message):
    if not ok:
        raise ValueError(message)


@dataclass(frozen=True)
class _Plan:
    initial: tuple
    actions: tuple
    anchors: tuple
    split: bool
    end: tuple = ()
    guard: str = ""


def _plans():
    # Drawing pigments. Two positive numbers in a lane can refer to
    # entirely different tickets, even when every statement looks identical.
    pigments = (
        ((1, 2), (0, 2, -1, -2), (0, 1, -2, -1), 1, 1),
        ((0, 0), (1, 0, 2, -2, -1), (2, 1, 0, -1, -2), 0, 1),
        ((0, 0, 0), (1, 3, 0, -3, 2, -1, -2), (2, 3, -3, 1, -2, -1), 2, 3),
        ((2, 0), (2, 0, 1, -1, -2), (0, 2, -2, -1), 2, 0),
        ((0, 0, 0), (3, -3, 1, 2, -2, -1), (2, 3, -3, 1, -1, -2), 0, 2),
        ((1, 2, 0, 0), (3, 0, 2, -3), (4, 1, -4, -1), 1, 3),
        ((0, 0), (1, 2, 0, -2, -1), (1, 0, 2, -1, -2), 1, 2),
        ((0, 0), (1, 0, -1), (2, 0, -2), 1, 1),
        ((1,), (0, 0), (1, -1), 1, 0),
        ((0,), (1, 0), (1, -1), 1, 1),
        ((2,), (1, 0, -1), (0, 0, -1), 0, 1),
        ((0, 0, 0), (3, 1, 2, -2, -1, -3), (3, 2, 1, -1, -2, -3), 1, 1),
        ((1, 2), (-1, 2, -2), (-2, 1, -1), 1, 1),
        ((0, 0), (1, 0, -1, 2, 0, -2), (2, 0, -2, 1, 0, -1), 3, 3),
    )
    for i, (initial, left, right, a, b) in enumerate(pigments):
        yield _Plan(initial, (left, right), (a, b), bool(i % 2))

    # Each lane has a neutral prefix, an exclusive board-use interval
    # of at least two atomic marks, and a neutral suffix. One pair at
    # each shape shares the same board, with or without ticket coverage.
    for i, pair in enumerate((((0, 2, 0), (0, 2, 0)), ((1, 3, 0), (0, 2, 1)),
                              ((0, 2, 1), (1, 3, 0)), ((1, 2, 1), (1, 2, 0)))):
        for guarded in (False, True):
            actions, starts, ends = [], [], []
            for first, size, last in pair:
                seq = (0,) * first + (1,) * guarded
                starts.append(len(seq))
                ends.append(len(seq) + size - 1)
                actions.append(seq + (0,) * size + (-1,) * guarded + (0,) * last)
            yield _Plan((0,) if guarded else (), tuple(actions), tuple(starts), bool(i % 2), tuple(ends))

    # Valid schedules which do not establish either side of the board
    # contract. Incomplete coordination is an attempt, not evidence of none.
    yield _Plan((0,), ((1, 0, 0, -1), (0, 0)), (1, 0), False, (2, 1), "one-sided")
    yield _Plan((0, 0), ((1, 0, 0, -1), (2, 0, 0, -2)), (1, 1), True, (2, 2), "different-tickets")
    yield _Plan((), ((0, 0), (0, 0)), (0, 0), True, (1, 1), "separate-boards")

    # Preserve the written spans separately from malformed contract steps.
    yield _Plan((0,), ((1, 1, -1), (0, 0)), (0, 1), True, guard="repeat-take")
    yield _Plan((1,), ((0, -1), (-1, 0)), (1, 0), False, guard="foreign-return")
    yield _Plan((2,), ((0, 1), (1, -1)), (1, 0), True, guard="already-held")
    for i, guard in enumerate(("reorder", "omit", "duplicate", "other-function")):
        yield _Plan((0,), ((1, 0, -1), (0, 1, -1)), (0, 1), i % 2 == 0, guard=guard)


def _file(ext, lanes):
    # A preview uses the very same mark. It is not a labelled event.
    side = "Pair" if len(lanes) == 2 else ("Left" if lanes[0][0] == 0 else "Right")
    file = "Paper" + side + "." + ext
    text = ("#" if ext == "py" else "//") + " 两支笔 · 颜色\n"
    if ext == "go":
        text += "package drawing\n"
    if ext == "java":
        text += "class Paper" + side + " {\n"
    call = "dot" + side + "()"

    def emit(name, count):
        nonlocal text
        if ext == "py":
            text += "def " + name + "():\n"
        else:
            prefix = {"java": "static void ", "rs": "fn ", "go": "func ",
                      "c": "void ", "cpp": "void "}.get(ext, "function ")
            suffix = "(void)" if ext == "c" else "()"
            if ext in ("ts", "tsx", "ets"):
                suffix += ": void"
            text += prefix + name + suffix + " {\n"
        points = []
        if not count and ext == "py":
            text += "    pass\n"
        for _ in range(count):
            text += "    "
            lo = len(text.encode())
            text += call
            points.append(dict(start=lo, end=len(text.encode())))
            text += "\n" if ext in ("go", "py") else ";\n"
        text += "\n" if ext == "py" else "}\n"
        return points

    emit("dot" + side, 0)
    locations = {}
    for index, length in lanes:
        locations[index] = emit(("arcWest", "arcEast")[index], length)
    emit("preview" + side, 1)
    if ext == "java":
        text += "}\n"
    return file, text, locations


def _question(ext, plan):
    files, lane_files, sites = {}, [None, None], [None, None]
    lengths = [(i, len(seq)) for i, seq in enumerate(plan.actions)]
    for members in ([[x] for x in lengths] if plan.split else [lengths]):
        name, text, positions = _file(ext, members)
        files[name] = text
        for i, spans in positions.items():
            lane_files[i] = name
            sites[i] = spans
    lanes = [[dict(pos, action=k) for pos, k in zip(spans, steps, strict=True)]
             for spans, steps in zip(sites, plan.actions, strict=True)]
    if plan.guard == "reorder":
        lanes[0][1], lanes[0][2] = lanes[0][2], lanes[0][1]
    if plan.guard == "omit":
        lanes[1].pop(0)
    if plan.guard == "duplicate":
        lanes[1][-1] = lanes[1][0]
    if plan.guard == "other-function":
        lanes[0][1] = lanes[1][0]
    peer = dict(file=lane_files[1], **sites[1][plan.anchors[1]])
    contract = dict(initial=list(plan.initial), lanes=lanes, peer=peer)
    q = dict(files=files, file=lane_files[0], site=sites[0][plan.anchors[0]], sites=sites, contract=contract)
    if plan.end:
        q["board"] = dict(shared=plan.guard != "separate-boards", exclusive=True,
                          closing=[sites[s][plan.end[s]] for s in (0, 1)])
    return dict(id=_hash(q), **q)


def _reference(plan):
    """Enumerate the complete tree of enabled prefixes, without memoization."""
    paths = Counter()
    states, edges, endings, waits = set(), set(), {}, {}
    overlap, cycles = None, None

    def visit(progress, held, first, word):
        nonlocal overlap, cycles
        seen = [progress[i] > plan.anchors[i] for i in (0, 1)]
        order = ("before" if first == 0 else "after") if all(seen) else "unobserved"
        key = (*progress, order)
        states.add(key)
        paths["prefixes"] += 1
        _check(paths["prefixes"] <= 25_000, "word enumeration budget")
        if plan.end and all(seen) and all(progress[i] <= plan.end[i] for i in (0, 1)):
            if overlap is None:
                overlap = list(word)
        ready, blocked = [], []
        for side in (0, 1):
            if progress[side] == len(plan.actions[side]):
                continue
            k = plan.actions[side][progress[side]]
            if k > 0 and held[k-1]:
                _check(held[k-1] == 2-side, "invalid self-take in reference")
                blocked.append(side + 1)
            else:
                _check(k >= 0 or held[-k-1] == side+1, "invalid return in reference")
                ready.append((side, k))
        proof = dict(schedule=list(word), progress=list(progress), owners=list(held),
                     order=order, blocked=blocked)
        if not ready:
            paths["maximal"] += 1
            endings.setdefault(key, proof)
            if len(blocked) == 2:
                paths["mutual"] += 1
                cycles = cycles or proof
            if len(blocked) == 1:
                paths["oneFinished"] += 1
        elif blocked:
            waits.setdefault(blocked[0], proof)
        for side, operation in ready:
            taken = list(held)
            if operation:
                taken[abs(operation)-1] = side+1 if operation > 0 else 0
            moved = list(progress)
            moved[side] += 1
            earlier = side if first is None and progress[side] == plan.anchors[side] else first
            dest = visit(tuple(moved), tuple(taken), earlier, word+(side+1,))
            edges.add((key, dest))
        return key

    visit((0, 0), plan.initial, None, ())
    orders = {x[2] for x in endings} - {"unobserved"}
    final = {"blocked" if item["blocked"] else "finish" for item in endings.values()}
    return dict(status=next(iter(final)) if len(final) == 1 else "mixed",
                order=next(iter(orders), "unobserved") if len(orders) <= 1 else "both",
                states=len(states), transitions=len(edges), paths=dict(paths),
                maximal=[endings[k] for k in sorted(endings)], temporary=[waits[k] for k in sorted(waits)],
                overlap=overlap, mutual=cycles)


def _label(plan):
    if plan.guard and not plan.end:
        return dict(group="unsupported", control=plan.guard)
    book = _reference(plan)
    if plan.guard:
        return dict(group="premise", control=plan.guard, book=book)
    if plan.end:
        free = not plan.initial and all(not k for lane in plan.actions for k in lane)
        _check(free == (book["overlap"] is not None) and book["status"] == "finish",
               "inconsistent board reference")
        return dict(group="label", cwe=820, changed=free, book=book)
    return dict(group="label", cwe=833, changed=book["mutual"] is not None, book=book)


def freeze():
    questions, labels = [], []
    for plan in _plans():
        y = _label(plan)
        for ext in _EXT:
            q = _question(ext, plan)
            questions.append(q)
            labels.append(dict(id=q["id"], **deepcopy(y)))
    _check(len({q["id"] for q in questions}) == len(questions), "repeated contracts")
    return questions, labels


def population(questions):
    """Require all lane events once per distinct source file, even under an invalid contract."""
    cases, members = {}, {}
    for q in questions:
        assigned = defaultdict(list)
        for name, steps in zip((q["file"], q["contract"]["peer"]["file"]), q["sites"], strict=True):
            rule = "stroke-" + name.rsplit(".", 1)[1]
            assigned[name].extend([rule, step["start"], step["end"]] for step in steps)
        members[q["id"]] = []
        for name, text in sorted(q["files"].items()):
            ext = Path(name).suffix
            key = _hash([ext, text])
            filename = "brush" + key[:20] + ext
            item = key, text, sorted(assigned[name])
            _check(cases.setdefault(filename, item) == item, "inconsistent source registration")
            members[q["id"]].append(key)
    return cases, members


def preregistration():
    questions, labels = freeze()
    cases, members = population(questions)
    return dict(queries=_hash(questions), labels=_hash(labels), count=len(questions),
                membership=_hash(members), population=_hash(cases), syntax=_hash(SELECTORS),
                files=len(cases), anchors=sum(len(v[2]) for v in cases.values()))


def manifest():
    from . import classroom_positions
    cases, _ = population(freeze()[0])
    return dict(preregistration(), **{k:v for k,v in classroom_positions.inventory(cases,SELECTORS).items()
                                    if k not in {"files", "anchors"}})


def _lane_indices(written, site):
    return written.index({k:site[k] for k in ("start", "end")})


def _position(q, side, site):
    file = q["file"] if side == 0 else q["contract"]["peer"]["file"]
    line = q["files"][file].encode()[:site["start"]].count(b"\n")+1
    return dict(file=file, line=line, byteOffset={k:site[k] for k in ("start","end")})


def _proof_body(item):
    return {k:v for k,v in item.items() if k != "schedule"}


def _replay(steps, start, finish, initial, proof):
    """Recompute a returned word from scratch, independent of the reference walker."""
    at = [0, 0]
    taken = list(initial)
    firsts, inside = [], None
    word = proof["schedule"]
    _check(type(word) is list and len(word) <= 24, "schedule bounds")
    for t, lane in enumerate(word, 1):
        _check(type(lane) is int and 1 <= lane <= 2, "unknown lane")
        i = lane-1
        _check(at[i] < len(steps[i]), "advancing a finished lane")
        change = steps[i][at[i]]
        if change > 0:
            _check(not taken[change-1], "taking an unavailable ticket")
            taken[change-1] = lane
        elif change < 0:
            _check(taken[-change-1] == lane, "returning without ownership")
            taken[-change-1] = 0
        if at[i] == start[i]:
            firsts.append(lane)
        at[i] += 1
        if finish and inside is None and all(start[s] < at[s] <= finish[s] for s in (0, 1)):
            inside = dict(prefix=word[:t], progress=at.copy())
    order = "unobserved" if len(firsts) != 2 else "before" if firsts[0] == 1 else "after"
    blocked, active = [], []
    for lane, pos in enumerate(at, 1):
        if pos == len(steps[lane-1]):
            continue
        active.append(lane)
        k = steps[lane-1][pos]
        if k > 0 and taken[k-1]:
            _check(taken[k-1] == 3-lane, "lane waiting on itself")
            blocked.append(lane)
    expect = dict(progress=at, owners=taken, order=order, blocked=blocked, schedule=word)
    _check(_raw(expect) == _raw(proof), "incorrect schedule annotation")
    return blocked == active, blocked == [1,2], inside


def _checked_lanes(q, result):
    _check(result["reasons"] == [] and result["assumptions"], "missing premises")
    given = q["contract"]
    _check(_raw(result["initial"]) == _raw(given["initial"]), "changed initial owners")
    _check(len(result["lanes"]) == 2, "missing lane")
    starts, ends, steps = [], [], []
    for i, lane in enumerate(result["lanes"]):
        written = q["sites"][i]
        _check(len(lane) == len(written) == len(given["lanes"][i]), "wrong lane length")
        starts.append(_lane_indices(written, q["site"] if i == 0 else given["peer"]))
        if "board" in q:
            ends.append(_lane_indices(written, q["board"]["closing"][i]))
            _check(ends[-1] > starts[-1], "board interval order")
        blocks, changes = set(), []
        for position, expected, actual in zip(written, given["lanes"][i], lane, strict=True):
            block = actual["block"]
            _check(type(block) is int and block >= 2 and block not in blocks, "unconfirmed block")
            blocks.add(block)
            want = dict(**_position(q,i,position), block=block, action=expected["action"])
            _check(_raw(want) == _raw(actual), "incorrect event action or position")
            changes.append(actual["action"])
        _check(_raw(lane[starts[-1]]) == _raw(result["target" if i == 0 else "peer"]),
               "incorrect selected event")
        steps.append(tuple(changes))
    return tuple(steps), tuple(starts), tuple(ends)


def _protected_by(seq, begin, end):
    held = set()
    for k in seq[:begin]:
        if k > 0:
            held.add(k)
        elif k < 0:
            held.remove(-k)
    _check(not any(seq[begin:end+1]), "ticket changes during a board mark")
    returned = {-k for k in seq[end+1:] if k < 0}
    return held & returned


def _decision(q, result, model):
    steps, starts, ends = _checked_lanes(q, result)
    replayed, waiting, overlap, cycle = [], [], None, None
    for key in ("status", "order", "states", "transitions"):
        _check(_raw(result[key]) == _raw(model[key]), "inconsistent graph coverage")
    for key in ("witnesses", "waiting"):
        for proof in result[key]:
            maximal, mutual, inside = _replay(steps, starts, ends, result["initial"], proof)
            if key == "witnesses":
                _check(maximal, "nonterminal proof")
                replayed.append(_raw(_proof_body(proof)))
                if mutual and cycle is None:
                    cycle = proof
                if inside and overlap is None:
                    overlap = dict(schedule=proof["schedule"], **inside)
            else:
                _check(not maximal and len(proof["blocked"]) == 1, "unconfirmed temporary wait")
                waiting.extend(proof["blocked"])
    _check(sorted(replayed) == sorted(_raw(_proof_body(w)) for w in model["maximal"]),
           "incomplete terminal coverage")
    _check(sorted(waiting) == sorted(w["blocked"][0] for w in model["temporary"]),
           "incomplete temporary coverage")
    trace = dict(terminalCount=len(replayed), waitingCount=len(waiting),
                 singleFinished=sum(len(w["blocked"]) == 1 for w in result["witnesses"]),
                 mutual=cycle, overlap=overlap)
    if not ends:
        return cycle is not None, trace

    board = q["board"]
    if board["shared"] is not True or board["exclusive"] is not True:
        return None, trace
    if result["status"] != "finish" or result["order"] != "both":
        return None, trace
    # The protocol explicitly exhausts the operations of both lanes.
    # Positive evidence needs a real common interior prefix from a returned
    # maximal schedule. Opposite event orders alone do not establish this.
    if not result["initial"] and all(not action for lane in steps for action in lane):
        return (True if overlap is not None else None), trace
    # Admission and release surround the whole board interval in each lane.
    # Check ownership in the two reported paths and enumerate the returned
    # operations for an independent universal non-overlap check.
    guard = [_protected_by(seq, start, end) for seq,start,end in zip(steps,starts,ends,strict=True)]
    common = guard[0] & guard[1]
    if not common or not result["waiting"]:
        return None, trace
    trace["sharedTickets"] = sorted(common)
    check = _reference(_Plan(tuple(result["initial"]), steps, starts, False, ends))
    _check(not check["overlap"] and not overlap, "unproven exclusion")
    for witness in result["waiting"]:
        blocked = witness["blocked"][0] - 1
        request = steps[blocked][witness["progress"][blocked]]
        _check(request in common, "unrelated temporary wait")
    return False, trace


def _grade(q, y, reply):
    _check(reply["file"] == q["file"] and _raw(reply["byteOffset"]) == _raw(q["site"])
           and reply["line"] == _position(q,0,q["site"])["line"], "wrong query selection")
    _check(list(reply["facts"]) == ["interleavings"], "unexpected fact")
    result = reply["facts"]["interleavings"]
    _check(result["kind"] == "interleavings", "wrong result protocol")
    if result["complete"] is False:
        _check(result["reasons"] and result["status"] == result["order"] == "unknown"
               and all(result.get(k) == [] for k in ("assumptions", "initial", "lanes", "witnesses", "waiting"))
               and all(result.get(k) is None for k in ("states", "transitions", "target", "peer")),
               "residual claim on unknown")
        return dict(value=None, status="guarded" if y["group"] == "unsupported" else "unknown")
    _check(result["complete"] is True and y["group"] != "unsupported", "unsupported contract accepted")
    value, trace = _decision(q, result, y["book"])
    if y["group"] == "premise":
        _check(value is None, "decision without board premise")
        return dict(value=None, status="outside", trace=trace)
    return dict(value=value, status="checked" if value is not None else "unproven", trace=trace)


def grade(q, y, reply):
    """Return an independently verified conditional observation, or None."""
    return _grade(q, y, reply)["value"]


def _safe_grade(q, y, reply):
    try:
        return _grade(q, y, reply)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        return dict(value=None, status="invalid", reason=str(exc) if type(exc) is ValueError else type(exc).__name__)


def observe(questions, reverse=False, *, timings=None, changes=None):
    from jstring import Inspector
    replies = {}
    for q in reversed(questions) if reverse else questions:
        key = q["id"]
        start = perf_counter_ns()
        try:
            files = list(q["files"].items())
            view = Inspector(dict(files[::-1] if reverse else files))

            def ask():
                return view.assess(q["file"], q["site"]["start"], q["site"]["end"],
                                   fact="interleavings", contract=deepcopy(q["contract"]))

            first = ask()
            cold = perf_counter_ns()-start
            replies[key] = json.loads(_raw(first))
            start = perf_counter_ns()
            second = ask()
            repeated = perf_counter_ns()-start
            if timings is not None:
                timings[key] = [cold, repeated]
            if _raw(first) != _raw(replies[key]) or _raw(second) != _raw(replies[key]):
                if changes is None:
                    raise ValueError("response changed")
                changes[key] = dict(live=first, repeat=second)
        except Exception as exc:
            if key in replies and changes is None:
                raise
            if key in replies:
                changes[key] = dict(error=type(exc).__name__)
            else:
                replies[key] = dict(error=type(exc).__name__)
    return replies


def collect():
    from . import classroom_positions
    inputs, _ = population(freeze()[0])
    return classroom_positions.collect(inputs, SELECTORS)


def _transport_details(cases, hits):
    rows = {}
    for name, (_, _, sites) in cases.items():
        expected, actual = set(map(tuple,sites)), set(map(tuple,hits[name]))
        rows[name] = dict(missed=[list(x) for x in sorted(expected-actual)],
                          unlabelled=[list(x) for x in sorted(actual-expected)])
    return rows


def tally(replies, hits):
    """Classroom additions parallel to path_examples.tally. Never promote a negative to a filter."""
    from . import classroom_positions, contextual_evidence
    questions, labels = freeze()
    cases, members = population(questions)
    transport, reached = classroom_positions.account(cases, SELECTORS, hits)
    _check(not set(replies) - set(members), "unregistered selected answers")
    counts, grades, details, blocked = defaultdict(Counter), Counter(), {}, set()
    for q, y in zip(questions, labels, strict=True):
        key = q["id"]
        result = _safe_grade(q, y, replies.get(key))
        result["aligned"] = set(members[key]) <= reached
        details[key] = result
        if not result["aligned"]:
            grades["unaligned"] += 1
        if result["status"] == "invalid":
            grades["invalid"] += 1
            blocked.add(Path(q["file"]).suffix[1:])
        if y["group"] != "label":
            grades[y["group"]+"-"+result["status"]] += 1
            continue
        observed = result["value"] if result["aligned"] else None
        grades["unknown" if observed is None else "conditional" if observed == y["changed"] else "wrong"] += 1
        contextual_evidence._record(counts, y["cwe"], q["file"], y["changed"], observed, conditional=True)
    stats, additions = {}, []
    # A malformed fact or failed protection quarantines its grammar for both questions.
    invalid = {contextual_evidence.advanced.EXTENSIONS[ext] for ext in blocked}
    for (code, lang), items in sorted(counts.items()):
        stats.setdefault(str(code), {})[lang] = dict(items)
        if lang not in invalid and items["correctPositive"] and items["correctNegative"] and not items["wrong"]:
            additions.append(dict(cwe=code, language=lang, contract=NAMES[code],
                                  **{k:items[k] for k in ("positive","negative","positiveMissed",
                                                         "negativeRetained","unknown")}))
    return additions, dict(transport=transport, transfers=_transport_details(cases,hits), grades=dict(grades),
                           stats=stats, details=details, quarantined=sorted(invalid))


def _time(series):
    items = sorted(series)
    n = len(items)
    return dict(n=n, total=sum(items), p50=items[(n-1)//2], p95=items[(95*n-1)//100]) if n else dict(n=0)


FROZEN = dict(queries="c67231918defd41c6b3f387e17ca0e866f5961b828356148dbfa67884859a609",
              labels="9a81ec7eb884197ee2fa042168e5b79617b01c9a6357a1443085fee7e1fd87a1",
              count=320, files=190, anchors=1170,
              membership="cb65c8ad037a9b4601077ac841d4a0cf4a587c13ad35810b7d27e74ad7663bf1",
              population="194e9f11d691b2e086ff1f13434dbb68db25c873904985c0ed11073e76e647dc",
              syntax="919751cb71c5c7f59712060486edbd5a162d190dd9256a9a8a697b24bed07cba")


def _validate():
    _check(preregistration() == FROZEN, "changed questions, labels or positions")


def run(engine, *, reverse=False):
    _validate()
    from evaluation.cwe.replay import engine_digest
    _check(engine_digest() == engine, "unregistered engine")
    start = perf_counter_ns()
    hits = collect()
    transport_ns = perf_counter_ns() - start
    clock, changes = {}, {}
    replies = observe(freeze()[0], reverse, timings=clock, changes=changes)
    additions, stats = tally(replies,hits)
    _check(engine_digest() == engine, "changed engine during collection")
    return dict(engine=engine, reverse=reverse, manifest=manifest(), hits=hits, replies=replies,
                hitDigest=_hash(hits), replyDigest=_hash(replies), changes=changes,
                transportNs=transport_ns, timings=clock, coldNs=_time(t[0] for t in clock.values()),
                repeatNs=_time(t[1] for t in clock.values()), additions=additions, report=stats)


def rescore(path):
    _validate()
    raw = Path(path).read_bytes()
    data = json.loads(gzip.decompress(raw) if raw.startswith(b"\x1f\x8b") else raw)
    _check(data["manifest"] == manifest() and _hash(data["hits"]) == data["hitDigest"]
           and _hash(data["replies"]) == data["replyDigest"], "changed inputs or observations")
    additions, stats = tally(data["replies"], data["hits"])
    _check(_raw(additions) == _raw(data["additions"]) and _raw(stats) == _raw(data["report"]),
           "recomputed classroom counts disagree")
    _check(data["coldNs"] == _time(t[0] for t in data["timings"].values())
           and data["repeatNs"] == _time(t[1] for t in data["timings"].values()), "changed timing summary")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine")
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--rescore", type=Path)
    args = parser.parse_args()
    if args.rescore:
        data = rescore(args.rescore)
    elif args.engine and args.out:
        data = run(args.engine, reverse=args.reverse)
        with args.out.open("xb") as stream:
            stream.write(_raw(data))
    elif not args.engine and not args.out and not args.reverse:
        _validate()
        print(json.dumps(FROZEN, sort_keys=True))
        return
    else:
        parser.error("measurement requires --engine and --out")
    print(json.dumps(dict(hitDigest=data["hitDigest"], replyDigest=data["replyDigest"],
                          changes=len(data["changes"]), additions=len(data["additions"]),
                          grades=data["report"]["grades"], transport=data["report"]["transport"]["totals"],
                          coldNs=data["coldNs"], repeatNs=data["repeatNs"]), sort_keys=True))


if __name__ == "__main__":
    main()
