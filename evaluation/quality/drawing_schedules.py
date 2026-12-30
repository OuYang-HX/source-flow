"""Independent two-lane action traces, finite schedule counts and witness replay.

The formulas and counts are registered independently of the analysis engine.
All exercise sources are inert UTF-8 text. Only candidate mode loads Inspector.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

_INPUTS = "afd2d8fda8549242e19d5546d14050ac6ec9d9cf5ba49340394a3a073bf32aa1"
_ANSWERS = "580d8280b47bf59fced8851892c6a94a936b209f2e54b2e06af2d361e12b864c"


FILES = dict(
    java="java",
    javascript="js",
    typescript="ts",
    tsx="tsx",
    arkts="ets",
    python="py",
    go="go",
    rust="rs",
    c="c",
    cpp="cpp",
)
TAGS = ("unobserved", "before", "after")


def encode(x):
    return (json.dumps(x, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


def digest(x):
    return sha256(encode(x)).hexdigest()


def hand():
    # Actions consume/return numbered counters. Anchors are one-based ordinals.
    # End codes are first count, second count, and N/B/A for unobserved/before/after.
    yield (), (0,), (0, 0), (1, 2), "finish both 12B,12A -"
    yield (1,), (0, -1), (1, 0), (2, 1), "finish before 22B 2"
    yield (2,), (1,), (0, -1), (1, 2), "finish after 12A 1"
    yield (0,), (1,), (1,), (1, 1), "blocked unobserved 10N,01N -"
    yield (0,), (1, -1), (1,), (1, 1), "mixed before 21B,01N 2"
    yield (0,), (0, 1), (0, 1, -1), (1, 1), "mixed both 21A,21B,23A,23B 1"
    yield (1, 2), (2,), (1,), (1, 1), "blocked unobserved 00N -"
    yield (0, 0), (1, 2), (2, 1), (1, 1), "blocked both 20N,02N,11B,11A -"
    yield (0,), (1, 0), (1, 0), (1, 1), "blocked unobserved 20N,02N 12"
    yield (1, 2, 0), (-1, 2, 3), (-2, 1, -1), (2, 2), "finish both 33B,33A 12"
    yield (0, 1, 2, 0), (-2, 3, -3), (-3, 2, -2), (2, 2), "finish both 33B,33A 12"
    yield (1,), (-1, 1, -1), (1,), (2, 1), "mixed before 31B,11N 2"
    yield (0,), (1, -1), (1, -1), (1, 1), "finish both 22B,22A 12"
    yield (0,), (1, -1), (1, 0), (1, 1), "mixed before 22B,02N 12"


def reference(initial, left, right, selected):
    """Enumerate actual prefixes, without merging histories during the walk."""
    lanes = left, right
    lengths = (len(left), len(right))
    assert sum(lengths) <= 10
    stack = [((), initial)]
    graph, edges = set(), set()
    finals = {}
    delays = {}
    leaves = 0

    def identity(history):
        i, j = history.count(1), history.count(2)
        if i < selected[0] or j < selected[1]:
            order = TAGS[0]
        else:
            x, y = ([k for k, s in enumerate(history) if s == idx][selected[idx - 1] - 1] for idx in (1, 2))
            order = TAGS[1] if x < y else TAGS[2]
        return i, j, order

    while stack:
        word, owners = stack.pop()
        source = identity(word)
        graph.add(source)
        successors = []
        waiting = []
        for side in (0, 1):
            if source[side] == lengths[side]:
                continue
            move = lanes[side][source[side]]
            if move > 0 and owners[move - 1]:
                assert owners[move - 1] != side + 1
                waiting.append(side + 1)
                continue
            new = list(owners)
            if move < 0:
                assert owners[-move - 1] == side + 1
                new[-move - 1] = 0
            if move > 0:
                new[move - 1] = side + 1
            extended = word + (side + 1,)
            successors.append((extended, tuple(new)))
            edges.add((source, identity(extended)))
        state = dict(progress=list(source[:2]), owners=list(owners), order=source[2], blocked=waiting)
        if not successors:
            assert finals.setdefault(source, state) == state
            leaves += 1
        elif waiting:
            assert len(waiting) == 1
            delays.setdefault(waiting[0], set()).add(word)
        stack.extend(successors)
    ended = {tuple(t["progress"]) == lengths for t in finals.values()}
    orders = {state[-1] for state in finals} - {TAGS[0]}
    return dict(
        status="mixed" if len(ended) == 2 else "finish" if True in ended else "blocked",
        order="both" if len(orders) == 2 else next(iter(orders), TAGS[0]),
        states=len(graph),
        transitions=len(edges),
        terminals=[finals[k] for k in sorted(finals)],
        waits=sorted(delays),
        maximalSchedules=leaves,
    )


def decode(code):
    status, order, term, wait = code.split()
    endings = {(int(k[0]), int(k[1]), TAGS["NBA".index(k[2])]) for k in term.split(",")}
    lanes = [] if wait == "-" else list(map(int, wait))
    return status, order, endings, lanes


def manual(index, diagram):
    initial, left, right, selection, expected = diagram
    model = reference(initial, left, right, selection)
    summary = (
        model["status"],
        model["order"],
        {(*record["progress"], record["order"]) for record in model["terminals"]},
        model["waits"],
    )
    assert summary == decode(expected), (index, summary, expected)
    return model


def large():
    # Joint completion orders split every cell past both anchors.
    from math import comb

    for m, n, a, b in ((12, 12, 10, 7), (12, 12, 12, 12), (1, 12, 1, 6), (12, 4, 6, 2)):
        x, y = m - a, n - b
        outcome = dict(
            status="finish",
            order="both",
            states=(m + 1) * (n + 1) + (x + 1) * (y + 1),
            transitions=m * (n + 1) + n * (m + 1) + x * (y + 1) + y * (x + 1),
            terminals=[dict(progress=[m, n], owners=[], order=order, blocked=[]) for order in TAGS[1:]],
            waits=[],
            maximalSchedules=comb(m + n, m),
        )
        yield (), (0,) * m, (0,) * n, (a, b), outcome
    # The first sequence alone may advance until it returns the first token.
    yield (1, 2, 0, 0), (0,) * 11 + (-1,), (1,) + (0,) * 10 + (-1,), (9, 3), dict(
        status="finish",
        order="before",
        states=25,
        transitions=24,
        terminals=[dict(progress=[12, 12], owners=[0, 2, 0, 0], order="before", blocked=[])],
        waits=[2],
        maximalSchedules=1,
    )


def local_actions(symbols, initial, lane):
    held = {i + 1 for i, x in enumerate(initial) if x == lane}
    actions = []
    for item in symbols:
        if not item:
            actions.append(0)
        elif item in held:
            actions.append(-item)
            held.remove(item)
        else:
            actions.append(item)
            held.add(item)
    return tuple(actions)


def exhaustive():
    # Each symbol is a local toggle or an ordinary event. No oracle output filters these.
    for initial in ((0,), (1,), (2,)):
        for symbols in product(range(2), repeat=5):
            a = local_actions(symbols[:3], initial, 1)
            b = local_actions(symbols[3:], initial, 2)
            for choice in product((1, 2, 3), (1, 2)):
                yield "one", initial, a, b, choice
    for initial in ((0, 0), (1, 2)):
        for j, symbols in enumerate(product(range(3), repeat=5)):
            a = local_actions(symbols[:2], initial, 1)
            b = local_actions(symbols[2:], initial, 2)
            yield "two", initial, a, b, (1 + j % 2, 1 + (j // 2) % 3)


def build(lang, lanes, choice, separate, statement, pad=None, crowd=False):
    grouped = ((0,), (1,)) if separate else ((0, 1),)
    files = {}
    events = [[], []]
    for seq in grouped:
        name = "Panel" if not separate else ("West", "East")[seq[0]]
        file = name + "." + FILES[lang]
        comment = "# " if lang == "python" else "// "
        text = comment + "绘图\n"
        if lang == "java":
            text += "class " + name + " {\n"
        if lang == "go":
            text += "package panel\n"
        for i in seq:
            task = ("west", "east")[i]
            mark = ("shade", "stamp")[i]

            def declaration(method):
                if lang == "java":
                    return "static void " + method + "() {"
                if lang == "go":
                    return "func " + method + "() {"
                if lang == "python":
                    return "def " + method + "():"
                if lang == "rust":
                    return "fn " + method + "() {"
                if lang == "cpp":
                    return "void " + method + "() {"
                if lang == "c":
                    return "void " + method + "(void) {"
                if lang == "javascript":
                    return "function " + method + "() {"
                return "function " + method + "(): void {"

            text += declaration(mark) + (" pass\n" if lang == "python" else "}\n")
            text += declaration(task) + "\n"
            if crowd and i == 0:
                text += ("    " + comment + "\n") * 2050
            for j, move in enumerate(lanes[i]):
                text += "    "
                start = len(text.encode())
                text += mark + "()"
                end = len(text.encode())
                if lang not in {"python", "go"}:
                    text += ";"
                if statement:
                    end = len(text.encode())
                events[i].append(
                    dict(file=file, line=text.count("\n") + 1, start=start, end=end, action=move)
                )
                text += "\n"
            text += "\n" if lang == "python" else "}\n"
        if lang == "java":
            text += "}\n"
        if pad and pad[0] in seq:
            count = pad[1] - len(text.encode()) - len(comment) - 1
            assert count >= 0
            text += comment + ("x" * count) + "\n"
            assert len(text.encode()) == pad[1]
        files[file] = text
    a = events[0][choice[0] - 1]
    b = events[1][choice[1] - 1]

    def site(event):
        return {k: event[k] for k in ("file", "start", "end")}

    rows = [[{k: e[k] for k in ("start", "end", "action")} for e in row] for row in events]
    return dict(files=files, target=site(a), contract=dict(peer=site(b), lanes=rows)), events


def valid(lang, key, initial, left, right, choice, model, separate, statement, pad=None):
    q, events = build(lang, (left, right), choice, separate, statement, pad)
    q["contract"]["initial"] = list(initial)
    q.update(id=lang + "/" + key, lang=lang)
    return q, dict(valid=True, selection=list(choice), lanes=events, **model)


def guards(lang):
    for n, tag in enumerate(
        (
            "omitted",
            "repeat",
            "transpose",
            "foreign",
            "empty",
            "same-entry",
            "nonholder",
            "retake",
            "missing-token",
            "self-held",
            "thirteen",
            "fifth",
            "peer-large",
            "syntax-budget",
        )
    ):
        left = (0,) * (13 if tag == "thirteen" else 3)
        right = (0, 0, 0)
        split = (n % 2 == 0 and tag not in {"same-entry", "foreign"}) or tag == "peer-large"
        q, events = build(
            lang,
            (left, right),
            (2, 2),
            split,
            n % 3 == 1,
            pad=(1, 16385) if tag == "peer-large" else None,
            crowd=tag == "syntax-budget",
        )
        c = q["contract"]
        c["initial"] = [0, 0]
        l, r = c["lanes"]
        if tag == "omitted":
            l.pop(0)
        if tag == "repeat":
            r[0] = dict(r[2])
        if tag == "transpose":
            l[0], l[1] = l[1], l[0]
        if tag == "foreign":
            l[0], r[0] = r[0], l[0]
        if tag == "empty":
            r.clear()
        if tag == "same-entry":
            c["lanes"][1] = [dict(row) for row in l]
            c["peer"] = dict(q["target"], start=l[0]["start"], end=l[0]["end"])
        if tag == "nonholder":
            r[0]["action"] = -1
        if tag == "retake":
            l[0]["action"] = l[2]["action"] = 2
        if tag == "missing-token":
            r[2]["action"] = 3
        if tag == "self-held":
            c["initial"] = [2, 1]
            r[0]["action"] = 1
        if tag == "fifth":
            c["initial"] = [0] * 5
        q.update(id=lang + "/guard-" + tag, lang=lang)
        yield q, dict(valid=False, reason=tag, wire=tag in {"empty", "thirteen", "fifth", "missing-token"})


def designs():
    for lang in FILES:
        for n, x in enumerate(hand()):
            yield valid(lang, "manual-" + str(n), *x[:4], manual(n, x), n % 2 == 1, n % 3 == 0)
        for n, x in enumerate(large()):
            yield valid(lang, "large-" + str(n), *x, n % 2 == 0, n % 3 != 1)
        q = (), (0, 0), (0,), (2, 1)
        yield valid(lang, "byte-limit", *q, reference(*q), True, True, pad=(1, 16384))
        yield from guards(lang)
    for n, (group, *x) in enumerate(exhaustive()):
        lang = list(FILES)[n % len(FILES)]
        yield valid(
            lang, "enum-" + group + "-" + str(n), *x, reference(*x), (n // 10) % 2 == 1, (n // 20) % 2 == 1
        )


def register():
    data = list(designs())
    q = [x for x, t in data]
    answers = {x["id"]: t for x, t in data}
    unique = {digest([x["files"], x["target"], x["contract"]]) for x in q}
    assert len(q) == len(unique) == len(answers)
    valid = [v for v in answers.values() if v["valid"]]
    info = dict(
        cases=len(q),
        inputs=digest(q),
        answers=digest(answers),
        valid=len(valid),
        guards=len(q) - len(valid),
        filesets=len({digest(x["files"]) for x in q}),
        terminalProofs=sum(len(t["terminals"]) for t in valid),
        waitProofs=sum(len(t["waits"]) for t in valid),
        statuses=dict(Counter(t["status"] for t in valid)),
        orders=dict(Counter(t["order"] for t in valid)),
        languages=dict(Counter(x["lang"] for x in q)),
    )
    if info["inputs"] != _INPUTS or info["answers"] != _ANSWERS:
        raise ValueError("the registered sources or labels have changed")
    return dict(inventory=info, queries=q, labels=answers)


def state_of(q, t, word):
    """Certificate check independent of model enumeration or canonical witness choice."""
    lanes = q["contract"]["lanes"]
    initial = q["contract"]["initial"]
    held = [{k + 1 for k, value in enumerate(initial) if value == i} for i in (1, 2)]
    cursors = [0, 0]
    observed = []
    assert type(word) is list and len(word) <= 24
    for lane in word:
        assert type(lane) is int and lane in (1, 2)
        j = lane - 1
        assert cursors[j] < len(lanes[j])
        action = lanes[j][cursors[j]]["action"]
        if action > 0:
            assert all(action not in retained for retained in held)
            held[j].add(action)
        if action < 0:
            assert -action in held[j]
            held[j].remove(-action)
        cursors[j] += 1
        if cursors[j] == t["selection"][j]:
            observed.append(lane)
    owners = [1 if k in held[0] else 2 if k in held[1] else 0 for k in range(1, len(initial) + 1)]
    blocked = []
    enabled = []
    for i, at in enumerate(cursors):
        if at >= len(lanes[i]):
            continue
        action = lanes[i][at]["action"]
        if action > 0 and (action in held[0] or action in held[1]):
            blocked.append(i + 1)
        else:
            enabled.append(i + 1)
    order = "before" if observed == [1, 2] else "after" if observed == [2, 1] else "unobserved"
    return dict(progress=cursors, owners=owners, order=order, blocked=blocked), enabled


def certificates(q, t, result):
    ends = []
    delays = []
    for key in ("witnesses", "waiting"):
        assert type(result[key]) is list
        for evidence in result[key]:
            state, enabled = state_of(q, t, evidence["schedule"])
            assert all(encode(evidence[k]) == encode(v) for k, v in state.items())
            if key == "witnesses":
                assert not enabled
                ends.append(encode(state))
            else:
                assert len(enabled) == 1 and len(state["blocked"]) == 1
                delays.append(state["blocked"][0])
    assert sorted(ends) == sorted(map(encode, t["terminals"]))
    assert sorted(delays) == t["waits"]


def anchors(q, t, result):
    assert type(result["lanes"]) is list and len(result["lanes"]) == 2
    for i, anchor in enumerate(("target", "peer")):
        actual = result["lanes"][i]
        assert type(actual) is list and len(actual) == len(t["lanes"][i])
        seen = set()
        for expected, record in zip(t["lanes"][i], actual, strict=True):
            assert type(record["block"]) is int and record["block"] >= 0 and record["block"] not in seen
            seen.add(record["block"])
            site = dict(
                file=expected["file"],
                line=expected["line"],
                action=expected["action"],
                byteOffset={k: expected[k] for k in ("start", "end")},
            )
            assert all(encode(record[k]) == encode(v) for k, v in site.items())
        assert encode(result[anchor]) == encode(actual[t["selection"][i] - 1])
    assert encode(result["initial"]) == encode(q["contract"]["initial"])


def check(q, t, answer):
    if not __debug__:
        raise ValueError("witness validation requires unoptimized Python")
    failures = []

    def verify(label, fn):
        try:
            fn()
        except (AssertionError, KeyError, TypeError, IndexError, ValueError):
            failures.append(label)

    def exact():
        assert answer["complete"] is True and answer["reasons"] == []
        for key in ("states", "transitions", "order", "status"):
            assert encode(answer[key]) == encode(t[key])

    def guard():
        assert answer["complete"] is False and type(answer["reasons"]) is list and answer["reasons"]
        assert answer["order"] == "unknown" and answer["status"] == "unknown"
        assert all(answer[k] is None for k in ("target", "peer", "states", "transitions"))
        assert all(answer[k] == [] for k in ("lanes", "initial", "witnesses", "waiting"))

    if t["valid"]:
        verify("outcome", exact)
        verify("anchors", lambda: anchors(q, t, answer))
        verify("proofs", lambda: certificates(q, t, answer))
    else:
        verify("guard", guard)
    return failures


def run(data, reverse=False):
    from jstring.inspection import Inspector

    groups = defaultdict(list)
    for q in data["queries"][:: (-1 if reverse else 1)]:
        groups[digest(q["files"])].append(q)
    rows = {}
    summary = Counter()
    for group in groups.values():
        instance = Inspector(group[0]["files"])
        for q in group:
            k = q["id"]
            t = data["labels"][k]

            def read():
                try:
                    target = q["target"]
                    obj = instance.assess(
                        target["file"],
                        target["start"],
                        target["end"],
                        fact="interleavings",
                        contract=deepcopy(q["contract"]),
                    )
                    return obj["facts"]["interleavings"]
                except (ValueError, TypeError, KeyError) as exc:
                    return dict(publicRejection=type(exc).__name__)

            result = deepcopy(read())
            reasons = check(q, t, result)
            if result != read():
                reasons.append("unstable")
            if "publicRejection" in result:
                summary["publicRejection"] += 1
            if t["valid"]:
                if "proofs" not in reasons:
                    summary["terminalProofs"] += len(t["terminals"])
                    summary["waitProofs"] += len(t["waits"])
                if result.get("complete") is not True:
                    summary["unknown"] += 1
                category = "supported"
            else:
                category = "shapeControl" if t["wire"] else "semanticControl"
                if result.get("complete"):
                    summary["falseAcceptance"] += 1
            summary[category + ("Failed" if reasons else "Exact")] += 1
            summary.update(reasons)
            rows[k] = dict(answer=result, errors=reasons)
    return dict(inventory=data["inventory"], summary=dict(summary), responses=rows, digest=digest(rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "candidate"))
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--verify", type=Path)
    parser.add_argument(
        "--strict",
        action="store_true",
        help="exit with failure after recording any mismatch, including API-level rejection",
    )
    opts = parser.parse_args()
    if not __debug__:
        raise SystemExit("witness validation requires unoptimized Python")
    data = register()
    report = data if opts.mode == "freeze" else run(data, opts.reverse)
    raw = encode(report)
    with opts.out.open("xb") as stream:
        stream.write(raw)
    print(
        json.dumps(
            {key: val for key, val in report.items() if key in {"inventory", "summary", "digest"}},
            sort_keys=True,
        )
    )
    if opts.verify and raw != opts.verify.read_bytes():
        raise SystemExit("response differs")
    if opts.strict and any(row["errors"] for row in report.get("responses", {}).values()):
        raise SystemExit("recorded schedule or contract discrepancies")


if __name__ == "__main__":
    main()
