"""Hand-labeled switch headers and local continuations on inert drawing examples."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path


_INPUTS = "8b473fc2fa918d760875776e935e6f047266e708057c79dfac31c258e0d3ef03"
_LABELS = "b3ab076aaf0df63b92b829bdbfc3e4c681821a88d48d3f577f1d319d4ea216fc"
_ECMA = {"javascript", "typescript", "tsx", "arkts"}
_LANGS = {
    "java": ("Panel.java", "class Panel {\nint draw(int tone, boolean gate) {\n    int ink = 0;"),
    "javascript": ("panel.js", "function draw(tone, gate) {\n    let ink = 0;"),
    "typescript": ("panel.ts", "function draw(tone: number, gate: boolean): number {\n    let ink: number = 0;"),
    "tsx": ("panel.tsx", "function draw(tone: number, gate: boolean): number {\n    let ink: number = 0;"),
    "arkts": ("panel.ets", "function draw(tone: number, gate: boolean): number {\n    let ink: number = 0;"),
    "go": ("panel.go", "package panel\nfunc draw(tone int, gate bool) int {\n    ink := 0"),
    "c": ("panel.c", "int draw(int tone, int gate) {\n    int ink = 0;"),
    "cpp": ("panel.cpp", "int draw(int tone, bool gate) {\n    int ink = 0;"),
}


def _samples(lang):
    # Each triple is (header, body, direct route to the next header).
    # A leading comment or an absent statement leaves an empty group.
    onward = lang != "go"
    loop = "for gate" if lang == "go" else "while (gate)"
    last = ("case 4", "return ink;", False)
    default = ("default", "break;", False)
    yield "empty-switch", [], {}
    yield "only-default", [("default", "ink = 1;", False)], {}
    yield "ordinary", [("case 0", "ink = 1;", onward), last], {}
    yield "default-middle", [("case 0", "break;", False), ("default", "ink = 2;", onward), last], {}
    yield "default-first", [("default", "return 1;", False), ("case 1", "ink = 3;", False)], {}
    yield "stack", [("case 0", "/* 青 */", None), ("case 1", "", None),
                    ("case 2", "ink = 3;", onward), default], {}
    yield "enter-stack", [("case 0", "ink = 1;", onward), ("case 1", "", None), default], {}
    yield "empty-statement", [("case 1", ";", onward), ("case 2", "{}", onward), default], {}
    yield "comment", [("case /* 色 */ 1", "ink = 2; /* break; default: */", onward), last], {}
    yield "conditional-exit", [("case 1", "if (gate) { break; }", onward), default], {}
    yield "conditional-return", [("case 1", "if (gate) { return 1; }", onward), last], {}
    yield "two-exits", [("case 1", "if (gate) { return 3; } else { break; }", False), default], {}
    yield "branch-then-break", [("case 1", "if (gate) { ink = 2; } break;", False), last], {}
    yield "branch-else", [("case 1", "if (gate) { break; } else { ink = 2; }", onward), last], {}
    yield "inner-loop", [("case 1", loop + " { break; }", onward), default], {}
    yield "outer-continue", [("case 1", "continue;", False), default], dict(loop=loop)
    nested = "switch (ink) { case 2: return 0; default: break; }"
    yield "nested-default", [("case 1", nested, onward), last], {}
    yield "nested-no-exit", [("case 1", nested.replace("break;", "return 2;"), False), last], {}
    if lang not in {"c", "cpp"}:
        yield "trailing", [("case 1", "ink = 2;", onward), ("default", "", False)], {}
    if lang in {"java", "go"}:
        yield "list", [("case 0, 2", "ink = 1;", onward), default], {}
    if lang == "java":
        yield "rule-block", [("case 1", "{ ink = 2; }", False), ("default", "{}", False)], dict(arrow=True)
        yield "rule-list", [("case 0, 1", "ink = 1;", False), ("case 2", "ink = 2;", False)], dict(arrow=True)
        yield "switch-value", [("case 1", "2;", None), ("default", "3;", None)], dict(
            arrow=True, context="value", status="unknown")
        yield "case-null-default", [("case null, default", "return 1;", None)], dict(
            status="default", declared_default=True, object_input=True)
        yield "guarded-pattern", [("case String text when gate", "{ return 1; }", None),
                                   ("default", "{ return 2; }", None)], dict(
            arrow=True, status="default", object_input=True)
    if lang == "go":
        yield "explicit", [("case 1", "ink = 2; fallthrough;", True), default], {}
        yield "explicit-default", [("default", "fallthrough;", True), last], {}
        yield "explicit-branch", [("case 1", "if (gate) { return 3; }; fallthrough;", True), last], {}
        yield "explicit-empty-next", [("case 1", "fallthrough;", True), ("case 2", "", None), default], {}
        yield "invalid-final", [("case 1", "fallthrough;", None)], dict(status="default")
        yield "invalid-position", [("case 1", "fallthrough; ink = 3;", None), default], dict(status="default")
        yield "type-switch", [("case int", "ink = 2;", None), default], dict(context="type", status="unknown")
    if lang in _ECMA | {"go"}:
        yield "ordered-label", [("case ink", "ink = 3;", None), default], dict(status="default")
    if lang in _ECMA | {"java"}:
        yield "cleanup", [("case 1", "try { ink = 1; } finally { ink = 2; }", None), default], dict(
            status="default")
        yield "named-break", [("case 2", "break outer;", None), last], dict(context="label", status="default")
    if lang in {"c", "cpp"}:
        yield "indirect-label", [("case 1", "if (gate) { default: ink = 3; }", None), last], dict(
            status="unknown")
        yield "jump", [("case 1", "goto done;", None), default], dict(context="goto", status="default")
    if lang in _ECMA | {"c", "cpp"}:
        yield "unreachable-tail", [("case 1", "break; ink = 2;", False), last], {}
    yield "unsupported-call", [("case 1", "ink = hue(tone);", None), default], dict(status="default")
    yield "wrong-selection", [("case 1", "ink = 2;", None), default], dict(context="name", status="unknown")
    if lang in {"java", "go", "cpp"}:
        for count, target in ((64, "complete"), (65, "default"), (129, "unknown")):
            yield f"groups-{count}", [(f"case {i}", "break;", False) for i in range(count - 1)] + [
                default], dict(status=target)
    if lang in {"java", "javascript"}:
        yield "oversize", [("case 1", "/*" + " " * 16_384 + "*/ break;", None), default], dict(
            status="unknown")


def _site(raw, start, end):
    return dict(line=1 + raw.count(b"\n", 0, start), byteOffset=dict(start=start, end=end))


def _render(lang, key, samples, *, arrow=False, object_input=False, status="complete", context=None,
            declared_default=None, loop=None):
    file, header = _LANGS[lang]
    if object_input:
        header = header.replace("int tone", "Object tone")
    if context == "type":
        header = header.replace("tone int", "tone any")
    source = "// 画板\n" + header + "\n    "
    if loop:
        source += loop + " {\n        "
    if context == "value":
        source += "ink = "
    if context == "label":
        source += "outer: "
    start = len(source.encode())
    source += ("switch tone.(type) {" if context == "type" else "switch (tone) {")
    groups, has_default = [], False
    for title, statements, onward in samples:
        source += "\n        "
        offset = len(source.encode())
        source += title
        site = _site(source.encode(), offset, len(source.encode()))
        source += " -> " if arrow else ": "
        if lang == "go":
            statements = statements.replace("} break;", "}; break;")
        source += statements
        default = title == "default"
        has_default |= default
        empty = statements in {"", "/* 青 */"}
        if status == "complete":
            assert (onward is None) == (empty and len(groups) + 1 < len(samples))
        groups.append(dict(labels=[dict(**site, kind="default" if default else "case")],
                           empty=empty, fallsThrough=onward))
    source += "\n    }"
    end = len(source.encode())
    if context == "value":
        source += ";"
    if context == "goto":
        source += "\ndone:"
    if loop:
        source += "\n        break;\n    }"
    source += "\n    return ink;\n}\n" + ("}\n" if lang == "java" else "")
    if context == "name":
        start = source.encode().index(b"tone", start)
        end = start + 4
    if declared_default is not None:
        has_default = declared_default
    q = dict(id=lang + "/" + key, lang=lang, file=file, source=source,
             site=_site(source.encode(), start, end))
    label = dict(status=status, defaultComplete=status != "unknown",
                 hasDefault=has_default if status != "unknown" else None,
                 groups=groups if status == "complete" else [])
    return q, label


def _encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


def _digest(value):
    return sha256(_encode(value)).hexdigest()


def register():
    queries, labels, by_lang = [], {}, {}
    for lang in _LANGS:
        counts = Counter()
        for key, samples, options in _samples(lang):
            q, label = _render(lang, key, samples, **options)
            assert q["id"] not in labels
            queries.append(q)
            labels[q["id"]] = label
            counts[label["status"]] += 1
        by_lang[lang] = dict(counts)
    assert len(queries) == len({(q["lang"], q["source"], *q["site"]["byteOffset"].values()) for q in queries})
    if (_digest(queries), _digest(labels)) != (_INPUTS, _LABELS):
        raise ValueError((_digest(queries), _digest(labels)))
    rows = [g for label in labels.values() for g in label["groups"]]
    inventory = dict(inputs=_INPUTS, labels=_LABELS, cases=len(queries), groups=by_lang,
                     distinctTexts=len({q["source"] for q in queries}),
                     status=dict(Counter(l["status"] for l in labels.values())),
                     rows=len(rows), empty=sum(g["empty"] for g in rows),
                     yes=sum(g["fallsThrough"] is True for g in rows),
                     no=sum(g["fallsThrough"] is False and not g["empty"] for g in rows))
    return dict(inventory=inventory, queries=queries, labels=labels)


def _read(view, q, mode):
    file, pos = q["file"], q["site"]["byteOffset"]
    if mode == "old":
        return view.at(file, **pos, facts="syntax,control,dominance")
    if mode == "public":
        return view.at(file, **pos, facts="switch_routes")["facts"]["switch_routes"]
    from jstring.structure import enclosing
    from jstring.switch_routes import describe
    node = view.evaluator.exact_node(file, **pos)
    return describe(view._ensure_flow(), file, node, view._unit(enclosing(node), view.evaluator.language_of(file)))


def _inside(item, span):
    offset = item["byteOffset"]
    return span["start"] <= offset["start"] < offset["end"] <= span["end"]


def _entries(graph, labels):
    if not graph["complete"] or len(graph["selectedBlocks"]) != 1:
        return None
    test, = graph["selectedBlocks"]
    if graph["blocks"][test]["kind"] != "switch":
        return None
    dispatch = [e["to"] for e in graph["edges"] if e["from"] == test and e["kind"] in {"case", "default"}]
    result = []
    for group in labels:
        header = group["labels"][0]
        targets = [b for b in dispatch if graph["blocks"][b]["kind"] == header["kind"]
                   and _inside(graph["blocks"][b], header["byteOffset"])]
        if len(targets) != 1:
            return None
        result.append(targets[0])
    return result if sorted(result) == sorted(dispatch) else None


def _old(answer, q, label, counts):
    graph = answer["facts"]["dominance"]
    counts["ordinaryGraph"] += int(answer["facts"]["control"]["complete"])
    counts["extendedGraph"] += int(graph["complete"])
    if label["status"] == "complete":
        groups = label["groups"]
        targets = _entries(graph, groups)
        if targets is None:
            counts["noAlignedDispatch"] += 1
        else:
            counts["alignedDispatch"] += 1
            for i, group in enumerate(groups[:-1]):
                if group["empty"]:
                    continue
                tagged = any(e["kind"] == "fallthrough" and e["to"] == targets[i + 1]
                             for e in graph["edges"])
                if group["fallsThrough"]:
                    counts["tagged" if tagged else "missedTag"] += 1
                else:
                    counts["extraTag" if tagged else "noTag"] += 1
    return answer.get("byteOffset") == q["site"]["byteOffset"]


def _aligned(graph, expected, groups):
    targets = _entries(graph, expected)
    if targets is None or len(groups) != len(expected):
        return False
    edges = {(edge["from"], edge["to"]) for edge in graph["edges"]}
    for i, (row, truth) in enumerate(zip(groups, expected, strict=True)):
        if row.get("entry") != targets[i] or len(row["labels"]) != len(truth["labels"]):
            return False
        for name, header in zip(row["labels"], truth["labels"], strict=True):
            if any(name.get(k) != v for k, v in header.items()):
                return False
        if row.get("empty") is not truth["empty"] or row["fallsThrough"] is not truth["fallsThrough"]:
            return False
        path = row["blockPath"]
        if not truth["fallsThrough"]:
            if path:
                return False
            continue
        low = truth["labels"][0]["byteOffset"]["end"]
        high = expected[i + 1]["labels"][0]["byteOffset"]["start"]
        if not (len(path) >= 2 and path[0] == targets[i] and path[-1] == targets[i + 1]
                and len(set(path)) == len(path) and all(type(b) is int for b in path)
                and all(edge in edges for edge in zip(path, path[1:]))
                and all(_inside(graph["blocks"][b], dict(start=low, end=high)) for b in path[1:-1])):
            return False
    return True


def _score(answer, q, label, graph, counts):
    status = label["status"]
    full = status == "complete"
    default_ok = (answer.get("defaultComplete") is label["defaultComplete"]
                  and "hasDefault" in answer and answer["hasDefault"] is label["hasDefault"])
    counts["defaultFactExact" if default_ok else "defaultFactError"] += 1
    ok = (answer.get("kind") == "switch-routes" and all(answer.get(k) == v for k, v in q["site"].items())
          and answer.get("complete") is full and default_ok and bool(answer.get("reasons")) != full)
    rows = answer.get("groups")
    if full:
        ok = (ok and bool(answer.get("assumptions")) and _aligned(graph, label["groups"], rows))
        if not answer.get("complete"):
            counts["abstain"] += 1
        for i, group in enumerate(label["groups"]):
            if group["empty"]:
                continue
            actual = rows[i].get("fallsThrough") if rows and i < len(rows) else None
            tag = ("unknownRoute" if type(actual) is not bool else
                   ("TP" if actual else "FN") if group["fallsThrough"] else ("FP" if actual else "TN"))
            counts[tag] += 1
            if i + 1 != len(label["groups"]) and "groups-" not in q["id"]:
                counts["ordinary" + tag] += 1
    else:
        ok = ok and rows == []
        counts["falseAcceptance"] += int(bool(answer.get("complete")))
    counts[status + ("Exact" if ok else "Failed")] += 1
    return ok


def replay(data, mode, reverse=False, prior=None):
    from jstring.inspection import Inspector

    counts, by_lang, cases = Counter(), {}, {}
    if mode != "old" and (not prior or prior["inventory"] != data["inventory"]):
        raise ValueError("supply a matching public graph control with --old")
    for q in reversed(data["queries"]) if reverse else data["queries"]:
        label = data["labels"][q["id"]]
        view = Inspector({q["file"]: q["source"]})
        answer = deepcopy(_read(view, q, mode))
        row = Counter()
        if mode == "old":
            ok = _old(answer, q, label, row)
        else:
            graph = prior["cases"][q["id"]]["response"]["facts"]["dominance"]
            ok = _score(answer, q, label, graph, row)
        if _read(view, q, mode) != answer:
            row["repeatChanged"] += 1
            ok = False
        cases[q["id"]] = dict(ok=ok, response=answer)
        by_lang.setdefault(q["lang"], Counter()).update(row)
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
