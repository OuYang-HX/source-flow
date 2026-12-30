"""First direct read after one completed local write in small drawing exercises."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re


_INPUTS = "1d5d701937d017c1275a123536d8bf834fe41c20d925a363703abb55bac99dfd"
_LABELS = "766dc428b694de4da3c3d6ba66c9b08b50c478fef324e5edb6a128520df80f73"
_LANGUAGES = {
    "java": ("Board.java", "class Board {\n  static int paint(boolean gate, int step)"),
    "javascript": ("ink.js", "function paint(gate, step)"),
    "typescript": ("ink.ts", "function paint(gate: boolean, step: number): number"),
    "tsx": ("ink.tsx", "function paint(gate: boolean, step: number): number"),
    "arkts": ("ink.ets", "function paint(gate: boolean, step: number): number"),
    "go": ("ink.go", "package ink\nfunc paint(gate bool, step int) int"),
    "rust": ("ink.rs", "fn paint(gate: bool, step: i32) -> i32"),
    "python": ("ink.py", "def paint(gate: bool, step: int) -> int"),
    "c": ("ink.c", "int paint(int gate, int step)"),
    "cpp": ("ink.cpp", "int paint(bool gate, int step)"),
}
_ECMA = {"javascript", "typescript", "tsx", "arkts"}
_UNORDERED = {"c", "cpp", "go"}
_SITE = re.compile(r"([~@!$]+)([a-z]+)")


def _statement(item, lang):
    if item.startswith("local "):
        name, value = item[6:].split(" = ")
        if lang == "python":
            return f"{name} = {value}"
        if lang == "go":
            return f"{name} := {value}"
        if lang == "rust":
            return f"let mut {name}: i32 = {value}"
        if lang in _ECMA:
            hint = "" if lang == "javascript" else ": number"
            return f"let {name}{hint} = {value}"
        return f"int {name} = {value}"
    return item


def _render(lang, sequence, depth=1):
    rows = []
    python = lang == "python"
    prefix = "    " * depth
    for item in sequence:
        if isinstance(item, str):
            line = _statement(item, lang)
            rows.append(prefix + line + ("" if python or line.endswith("}") else ";"))
            continue
        name, condition, yes, *alternative = item
        if lang == "go" and name == "while":
            name = "for"
        if lang not in {"python", "go", "rust"}:
            condition = "(" + condition + ")"
        rows.append(prefix + name + " " + condition + (":" if python else " {"))
        rows.extend(_render(lang, yes or (["pass"] if python else []), depth + 1))
        if alternative:
            rows.append(prefix + ("else:" if python else "} else {"))
            rows.extend(_render(lang, alternative[0], depth + 1))
        if not python:
            rows.append(prefix + "}")
    return rows


def _program(lang, sequence):
    file, header = _LANGUAGES[lang]
    lines = ["# 画板" if lang == "python" else "// 画板", header + (":" if lang == "python" else " {")]
    lines.extend(_render(lang, sequence))
    if lang != "python":
        lines.append("}")
    if lang == "java":
        lines.append("}")
    return file, "\n".join(lines) + "\n"


def _cases(lang):
    # Labels describe structural continuations. The marker vocabulary is
    # independent of all parsers, instruction indexes and reachability facts.
    initial = "local ~@x = 1"
    yield "first", "must", [initial, "return !x"]
    yield "kill", "never", [initial, "$x = 2", "return x"]
    yield "copy", "must", [initial, "local y = !x", "x = 2", "return y"]
    yield "copy-back", "must", [initial, "x = !x", "return x"]
    yield "own-rhs", "never", ["local ~x = 1", "@x = x", "return 0"]
    yield "next-rhs", "must", ["local ~x = 1", "@x = x", "return !x"]
    yield "branch", "may", [initial, ("if", "gate", ["$x = step"]), "return !x"]
    yield "two-stores", "never", [initial, ("if", "gate", ["$x = step"], ["$x = 3"]), "return x"]
    yield "two-reads", "must", [initial, ("if", "gate", ["return !x"]), "return !x"]
    yield "early", "may", [initial, ("if", "gate", ["return 0"]), "return !x"]
    yield "inside", "must", ["local ~x = 1", ("if", "gate", ["@x = step"]), "return !x"]
    yield "nested", "may", [initial, ("if", "gate", [
        ("if", "step > 0", ["return !x"]), "$x = step"]), "return 0"]
    conjunction = " and " if lang == "python" else " && "
    disjunction = " or " if lang == "python" else " || "
    false = {"python": "False", "c": "0"}.get(lang, "false")
    true = {"python": "True", "c": "1"}.get(lang, "true")
    yield "optional", "may", [initial, ("if", "gate" + conjunction + "!x > 0", ["return 1"]), "return 0"]
    yield "skipped", "never", [initial, ("if", false + conjunction + "x > 0", ["return 1"]), "return 0"]
    yield "required", "must", [initial, ("if", true + conjunction + "!x > 0", ["return 1"]), "return 0"]
    yield "or-continuation", "must", [initial, ("if", "gate" + disjunction + "!x > 0", ["return !x"]),
                                        "return 0"]
    yield "loop", "may", [initial, ("while", "gate", []), "return !x"]
    yield "loop-overwrite", "may", [initial, ("while", "gate", ["$x = step"]), "return !x"]
    yield "in-loop", "may", ["local ~x = 1", ("while", "gate", ["@$x = step"]), "return !x"]
    if lang not in {"java", "python"}:
        yield "shadow", "may", [initial, ("if", "gate", ["local x = 2", "return x"]), "return !x"]
    if lang not in {"rust", "go"}:
        ternary = "!x if gate else 0" if lang == "python" else "gate ? !x : 0"
        yield "conditional", "may", [initial, "return " + ternary]
        test = "x if !x > 0 else 0" if lang == "python" else "!x > 0 ? x : 0"
        yield "condition-first", "must", [initial, "return " + test]
    if lang == "rust":
        yield "tail", "must", [initial, "return !x"]
    eq = " === " if lang in _ECMA else " == "
    status, first = ("unknown", "x") if lang in _UNORDERED else ("must", "!x")
    yield "two-operands", status, [initial, ("if", first + eq + "x", ["return 1"]), "return 0"]
    if lang not in {"c", "cpp", "rust"}:
        yield "compound", "must", [initial, "!x += 1", "return x"]
        yield "completed-update", "never", ["local ~x = 1", "local y = x", "@x += 1", "return y"]
    else:
        yield "unproved-update", "unknown", [initial, "x += step", "return x"]

    # The strict profile checks the entire selected body, including before
    # the chosen destination and beyond a first cut.
    yield "unreachable", "unknown", ["local ~x = 1", ("if", false, ["@x = step"]), "return x"]
    yield "not-write", "unknown", ["local ~x = 1", "return @x"]
    yield "unresolved", "unknown", [initial, "return extra"]
    yield "call-before", "unknown", ["local ~x = shade()", "@x = 1", "return x"]
    yield "call-after", "unknown", [initial, "x = 2", "return shade(x)"]
    yield "division", "unknown", [initial, "return x / step"]
    if lang in _ECMA:
        yield "capture", "unknown", [initial, "const read = () => x", "return x"]
        yield "tdz", "unknown", ["@x = 1", "local ~x = 2", "return x"]
    elif lang == "python":
        yield "capture", "unknown", [initial, "read = lambda: x", "return x"]
        yield "delete", "unknown", [initial, "del x", "return x"]
    elif lang == "java":
        yield "capture", "unknown", [initial, "java.util.function.IntSupplier read = () -> x", "return x"]
    elif lang == "go":
        yield "alias", "unknown", [initial, "_ = &x", "return x"]
    elif lang == "rust":
        yield "alias", "unknown", [initial, "let _copy = &x", "return x"]
    elif lang == "c":
        yield "alias", "unknown", [initial, "int *copy = &x", "return x"]
    else:
        yield "alias", "unknown", [initial, "int &copy = x", "return x"]
    if lang in _ECMA | {"java", "python"}:
        handler = ("try:\n        return x\n    finally:\n        pass" if lang == "python" else
                   "try { return x; } finally { }")
        yield "handler", "unknown", [initial, handler]
    if lang in {"go", "python", "rust"}:
        for count in (64, 65):
            arms = [("if", "gate", ["return !x"]) for _ in range(count - 1)]
            yield f"scale-{count}", "must" if count == 64 else "unknown", [initial, *arms, "return !x"]
    if lang in {"python", "cpp"}:
        comment = "#" if lang == "python" else "//"
        yield "bytes-over", "unknown", [initial, comment + " " * 16_384, "return x"]


_EXITS = {"own-rhs", "completed-update", "early", "nested", "optional", "skipped", "shadow", "conditional"}
_METHODS = ("uses", "use_paths", "obligations")


def _encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


def _digest(value):
    return sha256(_encode(value)).hexdigest()


def _annotate(lang, role, status, statements):
    file, text = _program(lang, statements)
    if role == "tail":
        text = text.replace("return !x;", "!x")
    sites = {key: [] for key in "~@!$"}
    source = ""
    start = 0
    for match in _SITE.finditer(text):
        source += text[start:match.start()]
        flags, name = match.groups()
        pos = len(source.encode())
        for flag in flags:
            sites[flag].append(dict(line=1 + source.count("\n"), byteOffset=dict(start=pos, end=pos + len(name))))
        source += name
        start = match.end()
    source += text[start:]
    selected, = sites["@"]
    declaration, = sites["~"]
    query = dict(id=lang + "/" + role, lang=lang, file=file, source=source, site=selected["byteOffset"])
    if status == "unknown":
        return query, dict(status=status)
    stops = [dict(kind="overwrite", **pos) for pos in sites["$"]]
    if role in _EXITS:
        stops.append(dict(kind="exit"))
    if role == "loop":
        stops.append(dict(kind="cycle"))
    assert bool(stops) == (status != "must")
    assert bool(sites["!"]) == (status != "never")
    return query, dict(status=status, declaration=declaration, definition=selected, firstUses=sites["!"],
                       definitionKind="update" if role == "completed-update" else "assignment",
                       stops=stops)


def register():
    queries, labels, groups = [], {}, {}
    for lang in _LANGUAGES:
        group = Counter()
        for args in _cases(lang):
            q, label = _annotate(lang, *args)
            assert q["id"] not in labels
            queries.append(q)
            labels[q["id"]] = label
            group[label["status"]] += 1
        groups[lang] = dict(group)
    assert len(queries) == len({(q["lang"], q["source"], *q["site"].values()) for q in queries})
    if (_digest(queries), _digest(labels)) != (_INPUTS, _LABELS):
        raise ValueError((_digest(queries), _digest(labels)))
    inventory = dict(inputs=_INPUTS, labels=_LABELS, groups=groups, cases=len(queries),
                     distinctTexts=len({q["source"] for q in queries}),
                     status=dict(Counter(l["status"] for l in labels.values())))
    return dict(inventory=inventory, queries=queries, labels=labels)


def _read(view, q, mode):
    file, site = q["file"], q["site"]
    if mode == "old":
        return view.at(file, **site, facts="syntax,flow,ir,reaching,uses,use_paths,obligations")
    if mode == "public":
        return view.at(file, **site, facts="local_uses")["facts"]["local_uses"]
    from jstring.local_uses import describe
    from jstring.structure import enclosing
    node = view.evaluator.exact_node(file, **site)
    return describe(view._ensure_flow(), file, node, view._unit(enclosing(node), view.evaluator.language_of(file)))


def _site(row):
    return dict(line=row.get("line"), byteOffset=row.get("byteOffset"))


def _events(row):
    reads = sorted((_site(r) for r in row.get("firstUses", [])), key=_encode)
    stops = sorted((dict(kind=s.get("kind"), **(_site(s) if s.get("kind") == "overwrite" else {}))
                    for s in row.get("stops", [])), key=_encode)
    return reads, stops


def _legacy(facts, name):
    """Join the old IDs only where the public data gives a unique location."""
    row = facts[name]
    if name != "obligations" or not row.get("complete"):
        return row
    definition, = row["definitions"]
    reach, stops = facts["reaching"], []
    for stop in definition["stops"]:
        evidence = stop
        if stop["kind"] == "overwrite":
            matches = [d for d in reach["definitions"]
                       if d["block"] == stop["block"] and d["slot"] == definition["slot"]]
            if len(matches) == 1:
                evidence = dict(stop, **_site(matches[0]))
        stops.append(evidence)
    return dict(row, firstUses=[reach["uses"][i] for i in definition["firstUses"]], stops=stops)


def _score_old(answer, q, label, counts):
    facts = answer["facts"]
    if answer.get("byteOffset") != q["site"]:
        counts["unaligned"] += 1
        return False
    guard = label["status"] == "unknown"
    for name in ("flow", "ir", "reaching"):
        counts[name + "Complete"] += int(bool(facts[name].get("complete")))
    any_direction, any_events = False, False
    for name in _METHODS:
        row = _legacy(facts, name)
        if guard:
            counts[name + ("GuardDirection" if row.get("complete") else "GuardUnknown")] += 1
        elif not row.get("complete"):
            counts[name + "Unknown"] += 1
        elif row.get("status") != label["status"]:
            counts[name + "OtherDirection"] += 1
        else:
            counts[name + "Direction"] += 1
            any_direction = True
            if _events(row) == _events(label):
                counts[name + "Events"] += 1
                any_events = True
    if not guard:
        counts["anyDirection"] += int(any_direction)
        counts["anyEvents"] += int(any_events)
    return True


def _proof(answer, q, label, reach):
    declaration, definition = answer["declaration"], answer["definition"]
    slot = definition["slot"]
    names, writes, reads = reach["slots"], reach["definitions"], reach["uses"]
    if not (type(slot) is int and 0 <= slot < len(names) and names[slot] == label["declaration"]
            and _site(declaration) == label["declaration"] and declaration["slot"] == slot
            and declaration["file"] == q["file"] and _site(definition) == label["definition"]
            and definition["kind"] == label["definitionKind"]):
        return False

    def consistent(site, rows, index):
        return (site["file"] == q["file"] and type(index) is int and 0 <= index < len(rows)
                and rows[index]["slot"] == slot == site["slot"] and site["block"] == rows[index]["block"]
                and _site(rows[index]) == _site(site))

    return (consistent(definition, writes, definition["id"])
            and all(consistent(u, reads, u["id"]) and definition["id"] in reads[u["id"]]["definitions"]
                    for u in answer["firstUses"])
            and all(type(s["block"]) is int and (s["kind"] != "overwrite"
                    or consistent(s, writes, s["definition"])) for s in answer["stops"])
            and _events(answer) == _events(label))


def _score(answer, q, label, previous, counts):
    guard = label["status"] == "unknown"
    ok = (answer.get("kind") == "local-write-uses" and answer.get("complete") is (not guard)
          and answer.get("status") == label["status"] and bool(answer.get("reasons")) == guard
          and bool(answer.get("assumptions")) != guard)
    if guard:
        return (ok and answer.get("definition") is None and answer.get("declaration") is None
                and answer.get("firstUses") == [] and answer.get("stops") == [])
    if ok:
        facts = previous["facts"]
        reach = dict(facts["reaching"], slots=facts["ir"]["slots"])
        ok = _proof(answer, q, label, reach)
    counts["direction" if answer.get("status") == label["status"] else
           "abstention" if not answer.get("complete") else "otherDirection"] += 1
    retained = [r for r in (_legacy(previous["facts"], name) for name in _METHODS)
                if r.get("complete") and r.get("status") == label["status"]]
    same = any(_events(r) == _events(label) for r in retained)
    counts[("kept" if same else "new") if ok else ("lost" if same else "miss")] += 1
    if retained and answer.get("status") != label["status"]:
        counts["lostDirection"] += 1
    return ok


def replay(data, mode, reverse=False, prior=None):
    from jstring.inspection import Inspector

    counts, by_lang, cases = Counter(), {}, {}
    if mode != "old" and (not prior or prior["inventory"] != data["inventory"]):
        raise ValueError("supply the matching original control with --old")
    for q in reversed(data["queries"]) if reverse else data["queries"]:
        label = data["labels"][q["id"]]
        view = Inspector({q["file"]: q["source"]})
        result = deepcopy(_read(view, q, mode))
        row = Counter()
        if mode == "old":
            ok = _score_old(result, q, label, row)
        else:
            previous = prior["cases"][q["id"]]["response"]
            ok = _score(result, q, label, previous, row)
            row[label["status"] + ("Exact" if ok else "Failed")] += 1
        if result != _read(view, q, mode):
            row["repeatChanged"] += 1
            ok = False
        cases[q["id"]] = dict(ok=ok, response=result)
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
