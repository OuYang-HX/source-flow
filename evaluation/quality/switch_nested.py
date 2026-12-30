"""Independent completion sets for drawing routines with nested local transfers."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path

from evaluation.quality.switch_routes import _aligned, _digest, _encode


_INPUTS = "941b324625b468ecc114522d8daa80d97e2dc25819bd20c0b207ec4d22ef721b"
_LABELS = "938c87ab9622242fdbed3c8a3f309009251d7547746a1fc783e37ac1ecaeb793"
_JS = {"javascript", "typescript", "tsx", "arkts"}
_FILES = dict(java="Paper.java", javascript="paper.js", typescript="paper.ts", tsx="paper.tsx",
              arkts="paper.ets", go="paper.go", c="paper.c", cpp="paper.cpp")


def _switch(key, first, last=None):
    arms = [("case 1", first)]
    if last is not None:
        arms.append(("default", last))
    return ("switch", key, arms)


def _outer(first):
    return ("switch", "tone", [("case 1", first), ("case 2", ("return",))])


def _if(yes, no=()):
    return ("if", yes, no)


def _through(body, lang):
    """Explicitly request the next header on Go's normal continuation."""
    if lang == "go" and "next" in _sequence(body, lang, True):
        return (*body, "fall")
    return body


def _programs(lang):
    call_exit = _switch("ink", ("call", "break"), ("return",))
    open_exit = _switch("ink", ("break",), ("call", "return"))
    never_exit = _switch("ink", ("call", "return"), ("return",))
    pass_arm = _switch("ink", _through(("call",), lang), ("break",))
    loop = ("loop", (open_exit, "break"))
    reset = ("while", (_if(("call", "continue"), ("break",)),))
    for name, body in (
        ("plain-inner", (_switch("ink", ("break",), ("return",)),)),
        ("nested-stop", (_switch("ink", ("return",), ("return",)),)),
        ("inner-break", (call_exit,)),
        ("inner-alternative", (open_exit,)),
        ("inner-returns", (never_exit,)),
        ("implicit-miss", (_switch("ink", ("call", "return")),)),
        ("only-inner", (pass_arm, "break")),
        ("outer-break", (open_exit, "break")),
        ("two-branches", (_if((call_exit,), (never_exit,)),)),
        ("direct-by-pass", (_if(("call", "break")),)),
        ("alternate", (_if(("call",), (_switch("tone", ("break",)),)),)),
        ("all-call", (_if(("call",), ("call",)),)),
        ("nested-loops", (reset,)),
        ("loop-break", (loop,)),
        ("inner-break-repeats", (("loop", (open_exit,)),)),
        ("continue-branch", (("loop", (_switch("ink", ("continue",), ("call", "break")), "break")),)),
        ("repeat-only", (("loop", (_if(("call", "continue"), ("return",)),)),)),
        ("inner-then-call", (open_exit, "call")),
        ("value", (_switch("ink", ("assigned", "break"), ("return",)),)),
        ("nested-argument", (_switch("ink", ("nested", "break"), ("return",)),)),
    ):
        yield name, _outer(_through(body, lang))
    # Independent route in the second arm excludes a spurious transfer
    # from a later dispatch in an enclosing loop.
    yield "outer-loop", ("while", (_switch("ink", ("call", "continue"), ("break",)), "break"))
    yield "depth", _outer(_through((_switch("ink", (loop,), ("return",)),), lang))
    if lang == "go":
        yield "go-implicit", _switch("tone", (open_exit,), ("return",))
    if lang in {"java", "cpp", "go", "typescript"}:
        for n in (64, 65):
            yield f"call-count-{n}", _switch("tone", ("call",) * n + ("break",), ("return",))


def _sequence(body, lang, normal):
    outcomes = {"next"}
    for item in body:
        if "next" not in outcomes:
            break
        outcomes = (outcomes - {"next"}) | _complete(item, lang, normal)
    return outcomes


def _complete(item, lang, normal):
    """Consume jumps at the nearest owner without constructing a graph."""
    if isinstance(item, str):
        if item == "call":
            return {"next"} if normal else {"opaque"}
        if item in {"assigned", "nested"}:
            return {"next"}  # Only used to render programs outside this model.
        return {item}
    tag = item[0]
    if tag == "if":
        return _sequence(item[1], lang, normal) | _sequence(item[2], lang, normal)
    if tag in {"while", "loop"}:
        child = _sequence(item[1], lang, normal)
        result = child - {"break", "next", "continue"}
        if tag == "while" or "break" in child:
            result.add("next")
        return result
    assert tag == "switch"
    result = set() if any(name == "default" for name, _ in item[2]) else {"next"}
    following = {"next"}
    for _, body in reversed(item[2]):
        own = _sequence(body, lang, normal)
        current = own - {"break", "next", "fall"}
        if "break" in own or (lang == "go" and "next" in own):
            current.add("next")
        if ("fall" if lang == "go" else "next") in own:
            current.update(following)
        result.update(current)
        following = current
    return result


def _directions(item, lang, normal):
    edges = []
    for _, statements in item[2][:-1]:
        outcomes = _sequence(statements, lang, normal)
        edges.append(("fall" if lang == "go" else "next") in outcomes)
    return [*edges, False]


def _head(lang):
    if lang == "java":
        return ("class Paper {\n  int mark(int v) { return v; }\n"
                "  int draw(int tone, int ink, boolean gate) {")
    if lang == "go":
        return ("package paper\nfunc mark(v int) int {return v}\n"
                "func draw(tone int, ink int, gate bool) int {")
    if lang == "javascript":
        return "function mark(v){return v;}\nfunction draw(tone, ink, gate) {"
    if lang in _JS:
        return ("function mark(v: number): number {return v;}\n"
                "function draw(tone: number, ink: number, gate: boolean): number {")
    flag = "bool" if lang == "cpp" else "int"
    return "int mark(int v){return v;}\nint draw(int tone, int ink, " + flag + " gate) {"


def _site(text, start):
    return dict(line=text.encode().count(b"\n", 0, start) + 1,
                byteOffset=dict(start=start, end=len(text.encode())))


class _Render:
    def __init__(self, lang):
        self.lang = lang
        self.text = "// 排版\n" + _head(lang)
        self.selected = []
        self.events = []
        self.owners = []

    def line(self, text, depth):
        self.text += "\n" + "  " * depth
        start = len(self.text.encode())
        self.text += text
        return start

    def sequence(self, body, depth):
        for item in body:
            self.render(item, depth)

    def render(self, item, depth=1):
        if isinstance(item, str):
            word = dict(call="mark(ink)", assigned="ink = mark(tone)", nested="mark(mark(tone))",
                        fall="fallthrough", **{"return": "return ink"}).get(item, item)
            start = self.line(word + ";", depth)
            event = dict(kind=item, start=start)
            if item in {"break", "continue"}:
                event["owner"] = next(p for p in reversed(self.owners)
                                      if item == "break" or p["kind"] != "switch")
            self.events.append(event)
            return
        tag = item[0]
        if tag == "if":
            self.line("if (gate) {", depth)
            self.sequence(item[1], depth + 1)
            if item[2]:
                self.line("} else {", depth)
                self.sequence(item[2], depth + 1)
            self.line("}", depth)
            return
        if tag == "switch":
            head = f"switch ({item[1]})"
        elif tag == "loop":
            head = "for" if self.lang == "go" else "for (;;)"
        else:
            head = "for gate" if self.lang == "go" else "while (gate)"
        start = self.line(head + " {", depth)
        owner = dict(kind=tag, start=start)
        self.owners.append(owner)
        index = len(self.events)
        if tag == "switch":
            headers = []
            for title, statements in item[2]:
                pos = self.line(title, depth + 1)
                headers.append(dict(**_site(self.text, pos), kind="default" if title == "default" else "case"))
                self.text += ":"
                self.sequence(statements, depth + 2)
        else:
            self.sequence(item[1], depth + 1)
        self.line("}", depth)
        owner["end"] = len(self.text.encode())
        self.owners.pop()
        if tag == "switch":
            self.selected.append((item, _site(self.text, start), headers, self.events[index:]))


def _source(lang, key, root):
    writer = _Render(lang)
    writer.render(root)
    text = writer.text + "\n  return ink;\n}\n" + ("}\n" if lang == "java" else "")
    for i, (item, site, headers, events) in enumerate(reversed(writer.selected)):
        calls = [e["start"] for e in events if e["kind"] == "call"]
        transfers = [e for e in events if "owner" in e]
        guard = len(calls) > 64 or any(e["kind"] in {"assigned", "nested"} for e in events)
        lower, upper = (_directions(item, lang, flag) for flag in (False, True))
        assert all(not a or b for a, b in zip(lower, upper, strict=True))
        status = "guard" if guard else "direct" if lower == upper else "conditional"
        q = dict(id=f"{lang}/{key}/{i}", lang=lang, file=_FILES[lang], source=text, site=site)
        label = dict(status=status, hasDefault=any(h["kind"] == "default" for h in headers),
                     headers=headers, calls=calls, transfers=transfers, lower=lower, upper=upper)
        yield q, label


def register():
    queries, labels, by_lang = [], {}, {}
    for lang in _FILES:
        counts = Counter()
        for name, root in _programs(lang):
            for q, label in _source(lang, name, root):
                assert q["id"] not in labels
                queries.append(q)
                labels[q["id"]] = label
                counts[label["status"]] += 1
        by_lang[lang] = dict(counts)
    assert len(queries) == len({(q["lang"], q["source"], *q["site"]["byteOffset"].values()) for q in queries})
    if (_digest(queries), _digest(labels)) != (_INPUTS, _LABELS):
        raise ValueError((_digest(queries), _digest(labels)))
    inventory = dict(inputs=_INPUTS, labels=_LABELS, cases=len(queries), groups=by_lang,
                     distinctTexts=len({q["source"] for q in queries}),
                     status=dict(Counter(l["status"] for l in labels.values())),
                     transfers=sum(len(l["transfers"]) for l in labels.values()))
    return dict(inventory=inventory, queries=queries, labels=labels)


_DIRECT = ["well-formed ordinary switch with normal scalar evaluations",
           "direct structural paths only, independent branch outcomes"]
_CONDITIONAL = [*_DIRECT, "standalone statement calls return normally"]


def _read(view, q, mode):
    file, pos = q["file"], q["site"]["byteOffset"]
    if mode == "old":
        return view.at(file, **pos, facts="switch_routes,dominance")
    if mode == "public":
        return view.at(file, **pos, facts="switch_routes")["facts"]["switch_routes"]
    from jstring.structure import enclosing
    from jstring.switch_routes import describe
    node = view.evaluator.exact_node(file, **pos)
    return describe(view._ensure_flow(), file, node, view._unit(enclosing(node), view.evaluator.language_of(file)))


def _transfers(graph, label):
    """Cross-check each pre-recorded lexical owner against a unique transfer edge."""
    points = {}
    for i, block in enumerate(graph["blocks"]):
        points.setdefault((block["kind"], block["byteOffset"]["start"]), []).append(i)
    edges = {}
    for edge in graph["edges"]:
        edges.setdefault(edge["from"], []).append(edge)
    for jump in label["transfers"]:
        blocks = points.get((jump["kind"], jump["start"]), [])
        if len(blocks) != 1 or len(edges.get(blocks[0], [])) != 1:
            return False
        edge, = edges[blocks[0]]
        if edge["kind"] != jump["kind"]:
            return False
        target, owner = graph["blocks"][edge["to"]], jump["owner"]
        inside = owner["start"] <= target["byteOffset"]["start"] < owner["end"]
        if inside != (jump["kind"] == "continue"):
            return False
    return True


def _routes(graph, label, projection, counts, prefix):
    expected = [dict(labels=[h], empty=False, fallsThrough=value)
                for h, value in zip(label["headers"], label["upper"], strict=True)]
    groups = projection.get("groups", [])
    for i, answer in enumerate(label["upper"][:-1]):
        actual = groups[i].get("fallsThrough") if i < len(groups) else None
        code = ("Unknown" if type(actual) is not bool else
                ("TP" if actual else "FN") if answer else ("FP" if actual else "TN"))
        counts[prefix + code] += 1
    if not (_aligned(graph, expected, groups) and _transfers(graph, label)):
        return False
    for i, group in enumerate(groups):
        if group["fallsThrough"]:
            path_calls = any(graph["blocks"][v]["byteOffset"]["start"] in label["calls"]
                             for v in group["blockPath"])
            if path_calls == label["lower"][i]:
                return False
    return True


def _score(answer, q, label, graph, counts):
    state = label["status"]
    direct = state == "direct"
    default_ok = (answer.get("defaultComplete") is True and answer.get("hasDefault") is label["hasDefault"])
    counts["defaultExact" if default_ok else "defaultError"] += 1
    ok = (answer.get("kind") == "switch-routes" and all(answer.get(k) == v for k, v in q["site"].items())
          and answer.get("complete") is direct and default_ok and bool(answer.get("reasons")) != direct)
    if direct:
        routes = _routes(graph, label, answer, counts, "direct")
        ok = ok and routes and answer.get("assumptions") == _DIRECT
        counts["directAnswered" if answer["complete"] else "directAbstain"] += 1
    else:
        ok = ok and answer.get("groups") == [] and answer.get("assumptions") == []
        counts["unsupportedAccepted"] += int(bool(answer.get("complete")))
    if state == "conditional":
        extra = answer.get("underNormalCalls", {})
        routes = _routes(graph, label, extra, counts, "conditional")
        ok = ok and routes and extra.get("complete") is True and extra.get("assumptions") == _CONDITIONAL
    else:
        ok = ok and "underNormalCalls" not in answer
    counts[state + ("Exact" if ok else "Failed")] += 1
    return ok


def replay(data, mode, reverse=False, prior=None):
    from jstring.inspection import Inspector

    counts, by_lang, cases = Counter(), {}, {}
    if mode != "old" and (not prior or prior["inventory"] != data["inventory"]
                          or prior["digest"] != _digest(prior["cases"])):
        raise ValueError("supply matching original switch and graph results with --old")
    source = None
    for q in reversed(data["queries"]) if reverse else data["queries"]:
        key, lang = q["id"], q["lang"]
        label = data["labels"][key]
        pair = q["file"], q["source"]
        if pair != source:
            source = pair
            view = Inspector(dict([pair]))
        response = deepcopy(_read(view, q, mode))
        row = Counter()
        baseline = response if mode == "old" else prior["cases"][key]["response"]
        graph = baseline["facts"]["dominance"]
        old = baseline["facts"]["switch_routes"]
        answer = old if mode == "old" else response
        matches = _score(answer, q, label, graph, row)
        if mode == "old":
            row["graphComplete"] += int(graph["complete"])
            ok = matches or (not old["complete"] and old["groups"] == [] and row["defaultExact"]
                             and bool(old["reasons"]) and "underNormalCalls" not in old)
            ok = bool(ok and response.get("byteOffset") == q["site"]["byteOffset"])
        else:
            ok = matches
            if old["complete"]:
                row["oldIdentical" if old == answer else "oldChanged"] += 1
                ok = ok and old == answer
            elif matches and label["status"] == "direct":
                row["addedDirect"] += 1
        if _read(view, q, mode) != response:
            row["repeatChanged"] += 1
            ok = False
        cases[key] = dict(ok=ok, matched=matches, response=response)
        by_lang.setdefault(lang, Counter()).update(row)
        counts.update(row)
    return dict(inventory=data["inventory"], counts=dict(counts), groups=by_lang,
                digest=_digest(cases), cases=cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "old", "typed", "public"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--verify", type=Path)
    parser.add_argument("--old", type=Path)
    args = parser.parse_args()
    ledger = register()
    prior = json.loads(args.old.read_bytes()) if args.old else None
    result = ledger if args.mode == "freeze" else replay(ledger, args.mode, args.reverse, prior)
    raw = _encode(result)
    with args.output.open("xb") as file:
        file.write(raw)
    print(json.dumps({k: v for k, v in result.items() if k in {"inventory", "counts", "digest"}}, sort_keys=True))
    if args.verify and args.verify.read_bytes() != raw:
        raise SystemExit("full output differs")
    if any(not row["ok"] for row in result.get("cases", {}).values()):
        raise SystemExit("review recorded discrepancies")


if __name__ == "__main__":
    main()
