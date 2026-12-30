"""Frozen Java class/member access annotations on inert drawing examples."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re


_INPUTS = "965c098dbba2fdc80701c54e45bbd89fb7e4f63bc1c941486b1d51f354cabbf3"
_LABELS = "17503a90fbb3f2a39b0fbedf3ff430b2c9238489e455993826e1e0a0d518263a"
_FILE = "Panel.java"
_MARK = re.compile(r"«|»|@([A-Za-z]+):(\w+)")
_MODES = {"r": "read", "w": "write", "b": "read-write"}
_RECEIVERS = {"": "simple", "t": "type", "h": "this"}


def _panels():
    # Roles are hand labels. Only the spans and their projections are computed.
    yield "empty", ""
    yield "unread", "static int @Ds:count; final int @Df:size = @I:7;"
    yield "only-local", "«static int @Ms:height(int y) { int n = y + 1; return n; }»"
    yield "constant", "static final int @Dsf:size = @I:2; «int @M:width() { return @r:size; }»"
    yield "instances", (
        "int @D:x, @D:y = @I:1;\n"
        "«void @M:move(int dx) { this.@wh:x = dx; @b:y += this.@rh:x; }»")
    yield "per-method", (
        "private static int @Ds:width = @I:3;\n"
        "«public static void @Ms:stretch() { @b:width++; }»\n"
        "«int @M:copy() { return Panel.@rt:width; }»\n"
        "«boolean @M:blank() { return false; }»")
    yield "order", (
        "«int @M:next() { /* 缩放 */ @w:scale = @r:scale + @r:step; return @r:scale; }»\n"
        "static int @Ds:scale; private final static int @Dsf:step = @I:1;")
    yield "same-line", (
        "static int @Ds:x, @Ds:y, @Ds:z; "
        "«static void @Ms:plot() { Panel.@wt:x = @w:y = @r:z; }»")
    yield "update", (
        "static int @Ds:x; int @D:y;\n"
        "«int @M:offset() { --Panel.@bt:x; return this.@bh:y++ + @r:x; }»")
    yield "guarded", (
        "volatile static boolean @Dsvb:visible = @I:false; int @D:size;\n"
        "«void @M:toggle(boolean test) { if (test && @r:visible) { @w:size = 1; }\n"
        " else { @w:visible = !@r:visible; } }»")
    yield "shadow-parameter", (
        "static int @Ds:edge;\n"
        "«static int @Ms:width(int @P:edge) { @lw:edge = @lr:edge + 2; return @lr:edge; }»")
    yield "shadow-qualified", (
        "static int @Ds:x; int @D:y;\n"
        "«void @M:place(final int @P:x, int @P:y) { Panel.@wt:x = @lr:x; this.@wh:y = @lr:y; }»")
    yield "shadow-block", (
        "static int @Ds:count;\n"
        "«static int @Ms:row() { @b:count++; { int @L:count = 1; @lb:count--; } return @r:count; }»")
    yield "shadow-peers", (
        "int @D:pen;\n"
        "«void @M:draw() { { int @L:pen = this.@rh:pen; @lb:pen++; }\n"
        " { int @L:pen = 3; this.@wh:pen = @lr:pen; } }»")
    yield "shadow-boolean", (
        "final static boolean @Dsfb:grid = @I:true;\n"
        "«boolean @M:flag(boolean flag) { boolean @L:grid = flag; return @lr:grid || Panel.@rt:grid; }»")
    yield "unused-shadow", "int @D:offset; «void @M:draw(int @P:offset) { this.@bh:offset++; }»"
    yield "mixed", (
        "private volatile int @Dv:n;\n"
        "static int @Ds:shade; static final boolean @Dsfb:active = @I:true;\n"
        "«int @M:render(int @P:shade) { return @r:active ? @lr:shade : (@r:n + Panel.@rt:shade); }»\n"
        "«void @M:clear() { this.@wh:shade = 0; this.@wh:n = @r:shade; }»")
    yield "bounds-fields", " ".join(f"static int @Ds:x{i};" for i in range(24))
    yield "bounds-methods", " ".join(f"«void @M:move{i}() {{ }}»" for i in range(16))
    yield "bounds-access", "static int @Ds:n; «void @M:move() {" + " @b:n++;" * 96 + " }»"
    # The class projection must decline. The chosen method remains independent.
    yield "sibling", "static int @Ds:tint; «int @M:value() { return @r:tint; }» void other() { value(); }"


def _guards():
    for key, body in {
        "instance-from-static": "int x; static int m() { return x; }",
        "this-from-static": "static int x; static int m() { return this.x; }",
        "type-instance": "int x; int m() { return Panel.x; }",
        "foreign": "static int x; int m() { return Paper.x; }",
        "obscured": "static int x; int m(int Panel) { return Panel.x; }",
        "obscured-field": "static int Panel, x; int m() { return Panel.x; }",
        "unknown": "int m() { return size; }",
        "member-chain": "static int x; int m() { return view.panel.x; }",
        "call": "static int n; int m() { return shade(n); }",
        "alias": "int n; int m(Panel p) { return p.n; }",
        "local-self": "static int n; int m() { int n = n; return n; }",
        "overlap": "static int n; int m(int n) { { int n = 1; } return n; }",
        "duplicate-field": "int n; static int n;",
        "duplicate-method": "int r() { return 1; } int r() { return 2; }",
        "blank": "static final int n;",
        "final-store": "static final int n = 2; void m() { n += 1; }",
        "final-local": "int n; void m(final int n) { n = 2; }",
        "modifiers": "volatile static final int n = 1;",
        "field-reference": "static int n; static int p = n;",
        "array": "static int[] points;",
        "array-dim": "int points[];",
        "block": "static int n; static { n = 1; }",
        "constructor": "int n; Panel() { n = 1; }",
        "nested": "static class Grid { int n; }",
        "syntax": "static int n = ;",
        "reserved": "int _;",
        "escaped": r"static int \u006e;",
        "fields-over": " ".join(f"int x{i};" for i in range(25)),
        "methods-over": " ".join(f"void m{i}() {{ }}" for i in range(17)),
        "access-over": "int n; void m() {" + " n++;" * 97 + " }",
        "bytes-over": "/*" + " " * 16_384 + "*/",
        "depth-over": "void m() {" + "{" * 65 + "}" * 65 + "}",
    }.items():
        yield key, "class Panel { " + body + " }", "Panel"
    yield "inherited", "class Panel extends Paper { int n; }", "Panel"
    yield "imports", "import static art.Grid.*; class Panel { int n; }", "Panel"
    yield "siblings", "class Panel { int n; } class Paper {}", "Panel"
    yield "selection", "class Panel { int hidden; }", "hidden"
    yield "body", "class Panel { void dot() { } }", "{ }"


def _encode(row):
    return (json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


def _digest(row):
    return sha256(_encode(row)).hexdigest()


def _range(start, end):
    return dict(start=start, end=end)


def _render(pattern):
    # Marker stripping is independent of the Java parser and of name resolution.
    source = "// 画板\n"
    start = len(source.encode())
    text = "class @C:Panel {\n" + pattern + "\n}"
    tokens, spans, tail = [], [], 0
    for mark in _MARK.finditer(text):
        source += text[tail:mark.start()]
        tail = mark.end()
        offset = len(source.encode())
        if mark[0] == "«":
            left = offset
        elif mark[0] == "»":
            spans.append(_range(left, offset))
        else:
            role, name = mark.groups()
            site = dict(line=source.count("\n") + 1, byteOffset=_range(offset, offset + len(name.encode())))
            tokens.append((role, name, site))
            source += name
    source += text[tail:]
    assert not any(s in source for s in "@«»")
    return source, _range(start, len(source.encode())), tokens, spans


def _projection(tokens, spans, chosen):
    fields, slots, methods, shadows = [], {}, [], {}
    for role, name, site in tokens:
        if role.startswith("D"):
            slots[name] = len(fields)
            fields.append(dict(declaration=site, static="s" in role, final="f" in role,
                               volatile="v" in role, type="boolean" if "b" in role else "int",
                               initializer=None, reads=0, writes=0))
        elif role == "I":
            fields[-1]["initializer"] = site
    index = -1
    for role, name, site in tokens:
        if role.startswith("M"):
            index += 1
            shadows.clear()
            if chosen is None or chosen == index:
                methods.append(dict(declaration=site, static="s" in role, accesses=[], shadowed=[]))
        elif index >= 0 and chosen in {None, index} and role[0] not in "DI":
            row = methods[-1]
            slot = slots[name]
            if role in {"P", "L"}:
                shadows[name] = dict(field=slot, origin="parameter" if role == "P" else "local",
                                     declaration=site, accesses=[])
                row["shadowed"].append(shadows[name])
            elif role.startswith("l"):
                shadows[name]["accesses"].append(dict(**site, mode=_MODES[role[1]]))
            else:
                row["accesses"].append(dict(**site, mode=_MODES[role[0]], field=slot,
                                             receiver=_RECEIVERS[role[1:]]))
                fields[slot]["reads"] += int(role[0] != "w")
                fields[slot]["writes"] += int(role[0] != "r")
    assert index + 1 == len(spans)
    return dict(status="exact", declaration=tokens[0][2], fields=fields, methods=methods,
                scope="class" if chosen is None else "method")


def register():
    queries, labels = [], {}
    guard = dict(status="unknown", scope=None, declaration=None, fields=[], methods=[])

    def add(key, text, site, label):
        assert key not in labels
        queries.append(dict(id=key, file=_FILE, source=text, site=site))
        labels[key] = label

    for order, (key, pattern) in enumerate(_panels()):
        text, whole, tokens, spans = _render(pattern)
        projection = _projection(tokens, spans, None)
        add(key, text, whole if order % 2 else projection["declaration"]["byteOffset"],
            guard if key == "sibling" else projection)
        for i, span in enumerate(spans):
            if key == "bounds-methods" and i not in {0, len(spans) - 1}:
                continue
            selected = _projection(tokens, spans, i)
            method = selected["methods"][0]
            add(f"{key}/m{i}", text, span if (i + order) % 2 else method["declaration"]["byteOffset"],
                selected)
    for key, text, name in _guards():
        raw = text.encode()
        start = raw.index(name.encode())
        add(key, text, _range(start, start + len(name)), guard)
        if b" m(" in raw:
            index = raw.index(b" m(") + 1
            add(key + "/m", text, _range(index, index + 1), guard)
    assert len({(q["source"], *q["site"].values()) for q in queries}) == len(queries)
    if (_digest(queries), _digest(labels)) != (_INPUTS, _LABELS):
        raise ValueError((_digest(queries), _digest(labels)))
    methods = [m for label in labels.values() for m in label["methods"]]
    fields = [f for label in labels.values() for f in label["fields"]]
    inventory = dict(inputs=_INPUTS, labels=_LABELS, cases=len(queries), sources=len({q["source"] for q in queries}),
                     scopes=dict(Counter(label["scope"] or "unknown" for label in labels.values())),
                     fieldRows=len(fields), methodRows=len(methods), static=sum(f["static"] for f in fields),
                     staticNonFinal=sum(f["static"] and not f["final"] for f in fields),
                     shadowed=sum(len(m["shadowed"]) for m in methods),
                     modes=dict(Counter(a["mode"] for m in methods for a in m["accesses"])))
    return dict(inventory=inventory, queries=queries, labels=labels)


def _read(view, q, mode, label):
    file, site = q["file"], q["site"]
    if mode == "public":
        return view.at(file, **site, facts="class_state")["facts"]["class_state"]
    if mode == "old":
        spans = []
        for method in label["methods"]:
            spans.extend(("field", a["byteOffset"]) for a in method["accesses"])
            spans.extend(("local", a["byteOffset"]) for s in method["shadowed"] for a in s["accesses"])
        return dict(primary=view.at(file, **site, facts="syntax,symbols,scoped_symbols"),
                    sites=[dict(role=role, answer=view.at(file, **pos, facts="symbols,scoped_symbols"))
                           for role, pos in spans])
    error = view.evaluator.source_error(file)
    if error:
        # No syntax node exists. Keep the inspector's ordinary front-end
        # refusal shape without inventing a class or member selection.
        return dict(complete=False, reasons=[error])
    from jstring.class_state import describe
    from jstring.structure import enclosing
    node = view.evaluator.exact_node(file, **site)
    unit = view._unit(enclosing(node), view.evaluator.language_of(file))
    return describe(view._ensure_flow(), file, node, unit)


def _baseline(answer, q, counts):
    primary = answer["primary"]
    counts["aligned"] += primary.get("byteOffset") == q["site"]
    counts["matrix"] += any("methods" in r and "fields" in r for r in primary["facts"].values())
    for site in answer["sites"]:
        counts[site["role"] + "Sites"] += 1
        for key, row in site["answer"]["facts"].items():
            counts[key + "LocalAt" + site["role"].title()] += bool(row.get("complete") and row.get("symbols"))
    return primary.get("byteOffset") == q["site"]


def _edges(row):
    for method in row.get("methods", ()):
        start = method["declaration"]["byteOffset"]["start"]
        for a in method["accesses"]:
            for mode in a["mode"].split("-"):
                yield start, a["field"], a["byteOffset"]["start"], mode


def _score(answer, q, label, counts):
    guard = label["status"] == "unknown"
    ok = (answer.get("kind") == "class-state" and answer.get("byteOffset") == q["site"]
          and answer.get("line") == 1 + q["source"].encode().count(b"\n", 0, q["site"]["start"])
          and answer.get("complete") is (not guard) and bool(answer.get("reasons")) == guard
          and bool(answer.get("assumptions")) != guard
          and _encode({key: answer[key] for key in label if key in answer}) == _encode(label))
    counts[(label["scope"] or "guard") + ("Exact" if ok else "Failed")] += 1
    if guard:
        counts["falseAcceptance"] += bool(answer.get("complete"))
        return ok
    if not answer.get("complete"):
        counts["abstention"] += 1
    expected, actual = Counter(_edges(label)), Counter(_edges(answer))
    counts["edgeTP"] += sum((actual & expected).values())
    counts["edgeFP"] += sum((actual - expected).values())
    counts["edgeFN"] += sum((expected - actual).values())
    if not q["id"].startswith("bounds-"):
        counts["ordinaryEdgeTP"] += sum((actual & expected).values())
        counts["ordinaryEdgeFP"] += sum((actual - expected).values())
        counts["ordinaryEdgeFN"] += sum((expected - actual).values())
    for i, f in enumerate(label["fields"]):
        predicted = answer.get("fields", [])
        got = predicted[i] if i < len(predicted) else {}
        counts["fieldExact" if _encode(f) == _encode(got) else "fieldMiss"] += 1
        for direction in ("reads", "writes"):
            truth = bool(f["static"] and not f["final"] and f[direction])
            found = bool(got and got["static"] and not got["final"] and got[direction])
            tag = ("TP" if found else "FN") if truth else ("FP" if found else "TN")
            counts[direction + (tag if got else "Unknown")] += 1
    return ok


def replay(data, mode, reverse=False):
    from jstring.inspection import Inspector

    previous, counts, cases = None, Counter(), {}
    for q in reversed(data["queries"]) if reverse else data["queries"]:
        label = data["labels"][q["id"]]
        if q["source"] != previous:
            previous = q["source"]
            view = Inspector({q["file"]: previous})
        answer = deepcopy(_read(view, q, mode, label))
        error = view.evaluator.source_error(q["file"])
        if error:
            rows = list(answer["primary"]["facts"].values()) if mode == "old" else [answer]
            ok = (label["status"] == "unknown" and bool(rows)
                  and all(r == dict(complete=False, reasons=[error]) for r in rows))
            counts["frontendRefused" if ok else "frontendFailure"] += 1
        else:
            ok = _baseline(answer, q, counts) if mode == "old" else _score(answer, q, label, counts)
        if _read(view, q, mode, label) != answer:
            counts["repeatChanged"] += 1
            ok = False
        cases[q["id"]] = dict(ok=ok, response=answer)
    return dict(inventory=data["inventory"], counts=dict(counts), digest=_digest(cases), cases=cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "old", "typed", "public"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    ledger = register()
    result = ledger if args.mode == "freeze" else replay(ledger, args.mode, args.reverse)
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
