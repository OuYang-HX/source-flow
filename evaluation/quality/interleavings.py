"""Two independent classroom routines. Enumerate words without executing any source."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from itertools import combinations
import json
from pathlib import Path
from time import perf_counter_ns

from .public_python_bindings import engine_digest
from .public_sql_lint import _digest, _save


BASELINE = "1b7f630421b380c75adb90bf5479c019b67be405299dbe5751c729703144f8a9"
INPUTS = "acdcdd77b983b109b7923a93d89c3691d10dd91dce1661c31a75b3a59166fa8c"
LABELS = "4e1598ae1c324ea63f5e2c9e76958fd9d4d7c4a71bc1f695cfc2f38faf011613"
FACT = "interleavings"
_LANGS = dict(java="java", javascript="js", typescript="ts", tsx="tsx", arkts="ets",
              python="py", go="go", c="c", cpp="cpp", rust="rs")
# Initial token owners, two action words, selected event indices, separate files.
_PLANS = (
    ("plain", (), (0,), (0,), 0, 0, False),
    ("separate", (), (0, 0, 0), (0, 0), 2, 0, True),
    ("first", (1,), (0, -1), (1, 0, -1), 0, 1, False),
    ("second", (2,), (1, 0, -1), (0, -1), 1, 0, True),
    ("shared", (0,), (1, 0, -1), (1, 0, -1), 1, 1, False),
    ("keep-east", (0,), (1, 0), (1, 0, -1), 1, 1, True),
    ("keep-west", (0,), (1, 0, -1), (1, 0), 1, 1, False),
    ("sole", (0,), (1, 0), (1, 0), 1, 1, True),
    ("opposite", (0, 0), (1, 2, -2, -1), (2, 1, -1, -2), 1, 1, False),
    ("both-held", (1, 2), (2, -2, -1), (1, -1, -2), 0, 0, True),
    ("early", (1, 2), (0, 2, -2, -1), (0, 1, -1, -2), 0, 0, False),
    ("one-done", (1,), (0, 0), (0, 1, -1), 1, 0, True),
    ("revisit", (1,), (-1, 1, 0, -1), (1, -1), 2, 1, False),
    ("four", (0, 0, 0, 0), (4, 3, -3, -4), (2, 1, -1, -2), 2, 1, True),
    ("two-way", (1, 2), (-1, 2, -2, 1), (1, -2, -1, 2), 1, 0, False),
    ("exchange", (1, 2), (-1, 2, 0, -2), (1, -2, -1), 2, 0, True),
    ("limit", (), (0,) * 12, (0, 0), 10, 1, False),
)
_OPEN = ("branch", "wrong-file", "wrong-peer", "same-function", "out-of-order", "partial", "duplicate",
         "omitted", "foreign-return", "double-take", "absent-token", "different-language")


def _part(lang, side, n, branch):
    mark, routine = "tint" + side, "paint" + side
    if lang == "python":
        source = f"def {mark}():\n    pass\n\ndef {routine}():\n"
    else:
        head = {"java": "static void", "javascript": "function", "typescript": "function", "tsx": "function",
                "arkts": "function", "c": "void", "cpp": "void", "rust": "fn", "go": "func"}[lang]
        args = "(void)" if lang == "c" else "(): void" if lang == "arkts" else "()"
        source = f"{head} {mark}{args} {{}}\n{head} {routine}{args} {{\n"
    steps = []
    for j in range(n):
        if branch and j == 1:
            if lang == "python":
                source += "    if True:\n    "
            elif lang in {"rust", "go"}:
                source += "    if true {\n    "
            else:
                source += "    if (1) {\n    " if lang == "c" else "    if (true) {\n    "
        source += "    "
        start = len(source.encode())
        source += mark + "()"
        steps.append(dict(start=start, end=len(source.encode())))
        source += "\n" if lang in {"python", "go"} else ";\n"
        if branch and j == 1 and lang != "python":
            source += "    }\n"
    return source + ("\n" if lang == "python" else "}\n\n"), steps


def _row(lang, name, initial, a, b, i, j, split):
    files = {}
    lanes, names = [], []
    for index, (side, actions) in enumerate((("East", a), ("West", b))):
        syntax = lang
        if name == "different-language" and index:
            syntax = "python" if lang != "python" else "javascript"
        title = "Canvas" if not split or not index else "Panel"
        file = title + "." + _LANGS[syntax]
        names.append(file)
        source = files.setdefault(file, ("# " if syntax == "python" else "// ") + "色卡\n"
                                  + (f"class {title} {{\n" if syntax == "java" else
                                     "package picture\n\n" if syntax == "go" else ""))
        text, events = _part(syntax, side, len(actions), name == "branch" and index == 0)
        base = len(source.encode())
        lanes.append([dict(start=e["start"] + base, end=e["end"] + base, action=k)
                      for e, k in zip(events, actions, strict=True)])
        files[file] += text
    for file in files:
        if file.endswith(".java"):
            files[file] += "}\n"

    def span(item):
        return {k: item[k] for k in ("start", "end")}

    selected = span(lanes[0][i])
    peer = dict(file=names[1], **span(lanes[1][j]))
    if name == "wrong-file":
        peer["file"] = "Blank." + _LANGS[lang]
    elif name == "wrong-peer":
        peer = dict(file=names[0], **span(lanes[0][0]))
    elif name == "same-function":
        lanes[1] = deepcopy(lanes[0])
        peer = dict(file=names[0], **span(lanes[1][j]))
    elif name == "out-of-order":
        lanes[0].reverse()
    elif name == "partial":
        lanes[1][0]["end"] -= 2
    elif name == "duplicate":
        lanes[1].append(dict(lanes[1][-1]))
    elif name == "omitted":
        del lanes[0][1]
    elif name == "foreign-return":
        lanes[0][0]["action"] = -1
    elif name == "double-take":
        lanes[0][1]["action"] = 1
    elif name == "absent-token":
        lanes[0][0]["action"] = 2
    return dict(key=lang + "/" + name, language=lang, files=files, file=names[0], selected=selected,
                contract=dict(peer=peer, lanes=lanes, initial=list(initial)))


def _words(n, m):
    # All unconstrained shuffles. The first unavailable step cuts a word short.
    for first in combinations(range(n + m), n):
        yield [1 if k in first else 2 for k in range(n + m)]


def _play(plan, word):
    """Simulate one finite prefix with explicit token owners and a visit log."""
    _, initial, a, b, i, j, _ = plan
    owners, done = list(initial), [0, 0]
    visits = []
    for lane in word:
        if type(lane) is not int or lane not in (1, 2):
            return None
        seq = (a, b)[lane - 1]
        index = done[lane - 1]
        if index >= len(seq):
            return None
        action = seq[index]
        if action > 0:
            if owners[action - 1]:
                return None
            owners[action - 1] = lane
        if action < 0:
            if owners[-action - 1] != lane:
                return None
            owners[-action - 1] = 0
        if index == (i if lane == 1 else j):
            visits.append(lane)
        done[lane - 1] += 1
    order = "unobserved" if len(visits) < 2 else "before" if visits[0] == 1 else "after"
    blocked = []
    for lane, (pos, seq) in enumerate(zip(done, (a, b), strict=True), 1):
        if pos < len(seq) and seq[pos] > 0 and owners[seq[pos] - 1]:
            blocked.append(lane)
    remaining = sum(pos < len(seq) for pos, seq in zip(done, (a, b), strict=True))
    return dict(progress=done, owners=owners, order=order, blocked=blocked), len(blocked) == remaining


def _enumerate(plan):
    finals, waits, states, edges = {}, set(), set(), set()
    for word in _words(len(plan[2]), len(plan[3])):
        previous = None
        for size in range(len(word) + 1):
            played = _play(plan, word[:size])
            if played is None:
                break
            item, maximal = played
            key = (*item["progress"], item["order"])
            states.add(key)
            if previous is not None:
                edges.add((previous, key))
            previous = key
            if maximal:
                finals[key] = item
                break
            waits.update(item["blocked"])
    outcomes = sorted(finals.values(), key=_digest)
    if not outcomes:
        raise AssertionError("no maximal schedule")
    endings = {"blocked" if item["blocked"] else "finish" for item in outcomes}
    orders = {item["order"] for item in outcomes} - {"unobserved"}
    return dict(status="mixed" if len(endings) > 1 else endings.pop(),
                order="both" if len(orders) > 1 else next(iter(orders), "unobserved"),
                states=len(states), transitions=len(edges), outcomes=outcomes, waiting=sorted(waits))


def _data():
    reference = {plan[0]: _enumerate(plan) for plan in _PLANS}
    rows, labels = [], {}
    for lang in _LANGS:
        for plan in _PLANS:
            row = _row(lang, *plan)
            rows.append(row)
            labels[row["key"]] = reference[plan[0]]
        for name in _OPEN:
            row = _row(lang, name, (0,), (1, 0, -1), (1, 0, -1), 2, 1, name == "different-language")
            rows.append(row)
            labels[row["key"]] = None
    if len(rows) != len(labels) or len(rows) != len({_digest({k: v for k, v in r.items() if k != "key"})
                                                  for r in rows}):
        raise ValueError("duplicate observation")
    return rows, labels


def inventory():
    rows, labels = _data()
    if _digest(rows) != INPUTS or _digest(labels) != LABELS:
        raise ValueError("input or answer drift")
    return dict(inputs=INPUTS, answers=LABELS, rows=rows, labels=labels)


def _position(row, file, span):
    line = row["files"][file].encode()[:span["start"]].count(b"\n") + 1
    return dict(file=file, line=line, byteOffset={k: span[k] for k in ("start", "end")})


def classify(row, label, answer):
    if answer.get("kind") != "interleavings":
        return "wrong-kind"
    if answer.get("complete") is False:
        valid = (answer.get("reasons") and answer.get("status") == answer.get("order") == "unknown"
                 and all(answer.get(k) == [] for k in ("assumptions", "initial", "lanes", "witnesses", "waiting"))
                 and all(answer.get(k) is None for k in ("states", "transitions", "target", "peer")))
        return ("missed" if label else "protected") if valid else "invalid-unknown"
    if label is None:
        return "overclaim"
    if (answer.get("complete") is not True or answer.get("reasons") != [] or not answer.get("assumptions")
            or any(s in json.dumps(answer) for s in ("tintEast", "tintWest", "paintEast", "paintWest"))):
        return "invalid"
    for key in ("status", "order", "states", "transitions"):
        if _digest(answer.get(key)) != _digest(label[key]):
            return "wrong-" + key

    obj = row["contract"]
    plan = next(q for q in _PLANS if row["key"].endswith("/" + q[0]))
    if answer["initial"] != obj["initial"] or len(answer["lanes"]) != 2:
        return "contract-drift"
    for i, file in enumerate((row["file"], obj["peer"]["file"])):
        sites, events = answer["lanes"][i], obj["lanes"][i]
        if len(sites) != len(events):
            return "incomplete-lane"
        blocks = set()
        for site, event in zip(sites, events, strict=True):
            expected = dict(_position(row, file, event), action=event["action"])
            block = site.get("block")
            if type(block) is not int or block < 2 or block in blocks or site != dict(expected, block=block):
                return "bad-site"
            blocks.add(block)
        if sites[plan[4 + i]] != answer["target" if i == 0 else "peer"]:
            return "misaligned"
    terminals, waiting = [], []
    for field in ("witnesses", "waiting"):
        for proof in answer[field]:
            schedule = proof["schedule"]
            if type(schedule) is not list or len(schedule) > 24:
                return "oversize-witness"
            replay = _play(plan, schedule)
            if replay is None:
                return "illegal-step"
            item, ended = replay
            if _digest(proof) != _digest(dict(item, schedule=schedule)):
                return "wrong-progress"
            if field == "witnesses":
                if not ended:
                    return "nonmaximal"
                terminals.append(item)
            else:
                if ended or len(item["blocked"]) != 1:
                    return "invalid-wait"
                waiting.extend(item["blocked"])
    if sorted(terminals, key=_digest) != label["outcomes"]:
        return "wrong-terminals"
    return "exact" if sorted(waiting) == label["waiting"] else "wrong-waits"


def _candidate(view, row):
    file, selection, obj = row["file"], row["selected"], row["contract"]
    from jstring.inspection import FACTS
    if FACT in FACTS:
        return view.assess(file, **selection, fact=FACT, contract=deepcopy(obj))["facts"][FACT]
    from jstring.interleavings import InterleavingContract, describe
    from jstring.structure import enclosing

    def node(name, span):
        return view.evaluator.exact_node(name, span["start"], span["end"])

    selected, peer = node(file, selection), obj["peer"]
    names = file, peer["file"]
    lanes = tuple(tuple((node(name, action), action["action"]) for action in steps)
                  for name, steps in zip(names, obj["lanes"], strict=True))
    contract = InterleavingContract(file, selected, names[1], node(names[1], peer), lanes, tuple(obj["initial"]))
    return describe(view._ensure_flow(), file, selected, view._unit(enclosing(selected), row["language"]),
                    contract=contract)


def _baseline(view, row):
    def query(file, a, b):
        fact = view.assess(file, b["start"], b["end"], fact="event_order",
                           contract=dict(predecessor={k: a[k] for k in ("start", "end")}))["facts"]["event_order"]
        return {k: fact[k] for k in ("complete", "status", "firstVisit", "repeatVisit", "reasons")}

    obj, names = row["contract"], (row["file"], row["contract"]["peer"]["file"])
    within = [query(file, a, b) for file, lane in zip(names, obj["lanes"], strict=True)
              for a, b in zip(lane, lane[1:])]
    cross = query(names[0], row["selected"], obj["peer"]) if names[0] == names[1] else None
    return dict(within=within, cross=cross)


def _baseline_grade(result):
    if any(not r["complete"] or r["status"] != "all" or r["firstVisit"] != "all"
           or r["repeatVisit"] != "unreachable" for r in result["within"]):
        return "local-miss"
    cross = result["cross"]
    if cross is None:
        return "separate-files"
    return "separate-functions" if cross["complete"] is False and cross["status"] == "unknown" else "cross-claim"


def measure(*, baseline=False, reverse=False):
    import jstring
    root = Path(jstring.__file__).parent
    engine = engine_digest(root)
    if baseline and engine != BASELINE:
        raise ValueError("baseline changed")
    data, records, calls, times = inventory(), [], Counter(), Counter()
    for row in data["rows"][::-1] if reverse else data["rows"]:
        label = data["labels"][row["key"]]
        record = dict(key=row["key"], language=row["language"])
        records.append(record)
        if baseline and not label:
            record["grade"] = "outside"
            continue
        query = _baseline if baseline else _candidate
        try:
            start = perf_counter_ns()
            view = jstring.Inspector(row["files"])
            answer = query(view, row)
            times["new"] += perf_counter_ns() - start
            record["answer"] = deepcopy(answer)
            start = perf_counter_ns()
            again = query(view, row)
            times["repeat"] += perf_counter_ns() - start
            if baseline:
                calls["adjacent"] += len(answer["within"])
                calls["localAll"] += sum(f["complete"] and f["status"] == "all" for f in answer["within"])
                calls["cross"] += int(answer["cross"] is not None)
            if again != record["answer"]:
                record["grade"] = "unstable"
            elif baseline:
                record["grade"] = _baseline_grade(answer)
            else:
                record["grade"] = classify(row, label, answer)
        except Exception as exc:
            record.update(grade="error", reason=type(exc).__name__)
    records.sort(key=lambda r: r["key"])
    exact = [r["answer"] for r in records if r["grade"] == "exact"]
    if engine_digest(root) != engine:
        raise ValueError("engine changed")
    return dict(inputs=INPUTS, labels=LABELS, engine=engine, baseline=baseline, reverse=reverse,
                responseSha256=_digest(records), rows=records, baselineCalls=calls,
                grades=Counter(r["grade"] for r in records),
                languages={k: Counter(r["grade"] for r in records if r["language"] == k) for k in _LANGS},
                status=Counter(r["status"] for r in exact), order=Counter(r["order"] for r in exact),
                terminalProofs=sum(len(r["witnesses"]) for r in exact),
                waitingProofs=sum(len(r["waiting"]) for r in exact),
                timesMs={k: round(v / 1e6, 3) for k, v in times.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "baseline", "candidate"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    result = inventory() if args.mode == "freeze" else measure(baseline=args.mode == "baseline", reverse=args.reverse)
    _save(args.out, result)
    print(json.dumps({k: v for k, v in result.items() if k not in {"rows", "labels", "languages"}}, sort_keys=True))


if __name__ == "__main__":
    main()
