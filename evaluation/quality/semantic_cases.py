"""Inert classroom texts, external requirements, and independent expected observations.

This module has no dependency on a parser, an analyzer or the transport. Byte
ranges come from the written fragments. Boolean truth denotes a deviation
under the stated requirement. None is reserved for an abstention control.
"""
from __future__ import annotations

from hashlib import sha256
import json

NAMES = {1049: "declared-large-table-with-many-joins-and-direct-subqueries",
         694: "distinct-active-layers-with-one-reference-key-in-a-unique-namespace",
         232: "unsupported-mode-needs-declared-fallback",
         393: "wrong-result-code-changes-displayed-action",
         394: "legitimate-unanticipated-result-needs-distinct-layout"}

LANG = {"java": "java", "py": "python", "js": "javascript", "ts": "typescript",
        "tsx": "tsx", "ets": "arkts", "go": "go", "rs": "rust", "c": "c", "cpp": "cpp"}
SELECTORS = {"site-" + ext: {"java": "method_invocation", "py": "call"}.get(ext, "call_expression")
             for ext in LANG}
SELECTORS.update({"scope-java": "method_declaration", "point-java": "return_statement",
                  "query-sql": "statement"})


def encoded(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def digest(obj):
    return sha256(encoded(obj)).hexdigest()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _at(source, text, after=0):
    raw = source.encode()
    start = raw.index(text.encode(), after)
    return dict(line=1 + raw[:start].count(b"\n"), byteOffset=dict(start=start, end=start + len(text.encode())))


def _request(key, anchor, site, fact, **extra):
    return dict(key=key, anchor=anchor, site=site, fact=fact, **extra)


def _case(ext, source, asks, policy, code, family, truth, *, guard=None, stress=False, **expected):
    require((truth is None) == bool(guard), "guard has a label")
    require(len({a["key"] for a in asks}) == len(asks), "duplicate query")
    q = dict(file="Canvas." + ext, source=source, requests=asks, policy=policy)
    uid = digest(q)
    return dict(id=uid, **q), dict(id=uid, cwe=code, family=family, changed=truth,
                                   guard=guard, stress=stress, **expected)


# The size and limits apply to the one named relation. Each direct subquery
# uses a separate scope. Both high and low controls are fixed before scanning.
def _queries():
    for style in ("scalar", "filter"):
        for tag, joins, subs, rows, limits, truth in (
            ("boundary", 5, 3, 1_000_000, (1_000_000, 5, 3), True),
            ("small", 5, 3, 999_999, (1_000_000, 5, 3), False),
            ("few-links", 4, 3, 1_000_000, (1_000_000, 5, 3), False),
            ("few-nested", 5, 2, 1_000_000, (1_000_000, 5, 3), False),
            ("low", 1, 1, 31, (32, 2, 2), False),
            ("local-contract", 2, 2, 32, (32, 2, 2), True),
            ("other-limit", 2, 2, 32, (32, 3, 2), False),
            ("larger", 6, 4, 1_500_000, (1_000_000, 5, 3), True),
            ("missing-size", 5, 3, None, (1_000_000, 5, 3), None),
            ("other-anchor", 5, 3, 1_000_000, (1_000_000, 5, 3), None),
            ("block-pressure", 5, 33, 1_000_000, (1_000_000, 5, 3), True),
        ):
            refs = [f"JOIN Hue{i} ON Tiles.ink = Hue{i}.ink" for i in range(1, joins + 1)]
            nested = [(f"(SELECT {i})" if style == "scalar" else f"(SELECT ink FROM Tint{i})")
                      for i in range(1, subs + 1)]
            query = "SELECT Tiles.ink"
            if style == "scalar":
                query += "".join(f", {item} AS tone{i}" for i, item in enumerate(nested, 1))
            query += "\nFROM Tiles\n" + "\n".join(refs)
            if style == "filter":
                query += "\nWHERE " + " AND ".join("Tiles.ink IN " + item for item in nested)
            source = "-- 画板\n" + query + "\n"
            table = _at(source, "Tiles", source.encode().index(b"FROM Tiles"))
            contract = dict(kind="shape", relation=table if tag != "other-anchor" else _at(source, "Tiles"),
                            rows=rows, minimum=list(limits))
            asks = [_request("query", "query-sql", _at(source, query), "syntax")]
            yield _case("sql", source, asks, contract, 1049, style + "-" + tag, truth,
                        guard=tag if truth is None else None, stress=tag == "block-pressure",
                        table=table, joins=[_at(source, s) for s in refs],
                        nested=[_at(source, s) for s in nested])


# Each layer is an object. A key is an opaque reference, never an integer
# interpreted as an object ID. Reading the keys after both assignments matters.
def _layers():
    for tag, same, shared, namespace, truth in (
        ("collision", "never", "always", "one", True),
        ("different", "never", "never", "one", False),
        ("partial", "never", "yes", "one", True),
        ("alias", "always", "always", "one", False),
        ("alias-overwrite", "always", "never", "one", False),
        ("exclusive", "yes", "yes", "one", False),
        ("together", "yes", "no", "one", True),
        ("other-board", "never", "always", "two", False),
        ("no-namespace", "never", "always", None, None),
        ("no-key-rule", "never", "never", "one", None),
        ("flag-pressure", "yes", "no", "one", True),
    ):
        count = 6 if tag == "flag-pressure" else 1
        flags = ["wide"] + ["flag" + str(i) for i in range(1, count)]
        header = ", ".join("boolean " + f for f in flags)
        other = dict(always="first", never="new Layer()", yes="wide ? first : new Layer()")[same]
        value = dict(always="ink", never="wash", yes="wide ? ink : wash", no="wide ? wash : ink")[shared]
        source = ("// 画层\nclass Token {}\nclass Layer { Token mark; }\nclass Canvas {\n"
                  f"  static Token inspect({header}) {{\n"
                  "    Layer first = new Layer();\n"
                  f"    Layer second = {other};\n"
                  "    Token ink = new Token();\n"
                  "    Token wash = new Token();\n"
                  "    first.mark = ink;\n"
                  f"    second.mark = {value};\n"
                  "    Token initial = first.mark;\n"
                  "    Token current = second.mark;\n"
                  "    return current;\n  }\n}\n")
        reads = [_at(source, item, source.encode().index(b"Token initial")) for item in ("first.mark", "second.mark")]
        variables = [_at(source, k) for k in ("first", "second", "initial", "current")]
        contract = dict(kind="keys", namespace=namespace, required="identity" if tag != "no-key-rule" else None,
                        variables=variables, reads=reads, field=_at(source, "mark"))
        asks = [_request("point", "point-java", _at(source, "return current;"), "object_paths")]
        masks = []
        for mask in range(1 << count):
            wide = bool(mask & 1)
            alias = same == "always" or (same == "yes" and wide)
            uses_ink = shared == "always" or (shared == "yes" and wide) or (shared == "no" and not wide)
            # Independent paper heap. The second store overwrites the first on an alias.
            first, second = 0, 0 if alias else 1
            keys = {first: 2}
            keys[second] = 2 if uses_ink else 3
            masks.append([first, second, keys[first], keys[second]])
        origin = [_at(source, "new Layer()"), None, _at(source, "new Token()"), None]
        if same != "always":
            origin[1] = _at(source, "new Layer()", origin[0]["byteOffset"]["end"])
        origin[3] = _at(source, "new Token()", origin[2]["byteOffset"]["end"])
        yield _case("java", source, asks, contract, 694, tag, truth, masks=masks, origins=origin,
                    flags=[_at(source, f) for f in flags], stress=tag == "flag-pressure",
                    guard=tag if truth is None else None)


def _function(ext, name, param, cases, fallback):
    has_arg = bool(param)
    if ext == "py":
        head = f"def {name}({param}):\n"
        body = "".join(f"    if {param} == {n}:\n        return {v}\n" for n, v in cases)
        return head + body + f"    return {fallback}"
    if ext == "java":
        head = "static int " + name + "(" + ("int " + param if has_arg else "") + ")"
    elif ext == "go":
        head = "func " + name + "(" + (param + " int" if has_arg else "") + ") int"
    elif ext == "rs":
        head = "fn " + name + "(" + (param + ": i32" if has_arg else "") + ") -> i32"
    elif ext in ("c", "cpp"):
        head = "int " + name + "(" + ("int " + param if has_arg else "void") + ")"
    else:
        arg = param + (": number" if has_arg and ext != "js" else "")
        head = "function " + name + "(" + arg + ")" + (": number" if ext != "js" else "")
    body = ""
    for n, v in cases:
        cond = f"{param} == {n}"
        if ext != "rs" and ext != "go":
            cond = "(" + cond + ")"
        body += "  if " + cond + " { return " + str(v) + "; }\n"
    return head + " {\n" + body + "  return " + str(fallback) + ";\n}"


def _integer_cases():
    # Last column is the independently tabulated result of the displayed action.
    for tag, setting, fallback, expected, truth in (
        ("low", 0, 11, 11, True), ("higher", 8, 17, 17, True),
        ("reset-low", 0, 23, 23, False), ("reset-high", 8, 23, 23, False),
        ("supported", 1, 11, 11, None), ("no-requirement", 8, 17, 17, None),
        ("unknown-mode", None, 23, None, None),
    ):
        mode = str(setting) if setting is not None else "choice"
        policy = dict(kind="fallback", supported=[1, 2], supplied=setting,
                      fallback=23 if tag != "no-requirement" else None)
        yield (232, tag, policy, truth, [("layout", "mode", [(1, 11), (2, 17)], fallback)],
               [("effect", f"layout({mode})", "layout", expected)], setting is None)

    # A narrow sheet has status 3, a wide sheet has status 7. The same action
    # function takes the status that should have been returned for that input.
    for tag, sheet, a, b, returned, seen, reference, truth in (
        ("wide", 2, 7, 3, 3, 12, 19, True), ("narrow", 1, 7, 3, 7, 19, 12, True),
        ("same-wide", 2, 3, 7, 7, 19, 19, False), ("same-narrow", 1, 3, 7, 3, 12, 12, False),
        ("same-action", 1, 7, 3, 7, 12, 12, False),
        ("missing-outcome", 1, 7, 3, 7, 19, 12, None),
        ("unknown-sheet", None, 7, 3, None, None, 12, None),
    ):
        status = {1: 3, 2: 7}.get(sheet)
        policy = dict(kind="report", sheet=sheet, result=status if tag != "missing-outcome" else None)
        # The preview remains a syntax observation even for an uncontracted row.
        probe = 7 if sheet == 2 else 3
        policy["probe"] = probe
        param = str(sheet) if sheet is not None else "choice"
        inner = f"report({param})"
        functions = [("report", "sheet", [(1, a)], b),
                     ("display", "code", [(3, 12)], 12 if tag == "same-action" else 19)]
        calls = [("effect", f"display({inner})", "display", seen), ("result", inner, "report", returned),
                 ("comparison", f"display({probe})", "display", reference)]
        yield 393, tag, policy, truth, functions, calls, sheet is None

    # The requested style is a legal *ordinary* mode outside the consumer's
    # anticipated subset. Returning the same layout for it can be intentional.
    for tag, sheet, chosen, default, returned, seen, truth in (
        ("third", 1, 8, 12, 8, 12, True), ("fourth", 1, 9, 14, 9, 14, True),
        ("third-ok", 1, 8, 21, 8, 21, False), ("fourth-ok", 1, 9, 27, 9, 27, False),
        ("anticipated", 2, 8, 12, 2, 12, None), ("outside-domain", 1, 6, 12, 6, 12, None),
        ("unknown-style", None, 8, 12, None, 12, None),
    ):
        policy = dict(kind="ordinary", actions=[[2, 12], [5, 14], [8, 21], [9, 27]], anticipated=[2, 5])
        param = str(sheet) if sheet is not None else "choice"
        inner = f"offer({param})"
        functions = [("offer", "sheet", [(1, chosen)], 2), ("arrange", "style", [(2, 12), (5, 14)], default)]
        calls = [("effect", f"arrange({inner})", "arrange", seen), ("result", inner, "offer", returned)]
        yield 394, tag, policy, truth, functions, calls, sheet is None


def _integers():
    for ext in LANG:
        for code, tag, policy, truth, functions, calls, dynamic in _integer_cases():
            prefix = ("# 画板\n" if ext == "py" else "// 画板\n")
            if ext == "java":
                prefix += "class Canvas {\n"
            elif ext == "go":
                prefix += "package canvas\n\n"
            source, declarations = prefix, {}
            for name, param, cases, fallback in functions:
                text = _function(ext, name, param, cases, fallback)
                source += text + "\n\n"
                declarations[name] = _at(source, text)
            roots = {}
            for key, call, _, _ in calls:
                if key == "result":   # the inner call already occurs in the expression
                    continue
                arg = "choice" if dynamic and key == "effect" else ""
                name = "preview" if key == "comparison" else "render"
                text = _function(ext, name, arg, [], call)
                source += text + "\n"
                roots[key] = _at(source, text)
            if ext == "java":
                source += "}\n"
            asks, expected = [], {}
            for key, call, target, value in calls:
                asks.append(_request(key, "site-" + ext, _at(source, call), "state"))
                offset = declarations[target]["byteOffset"]["start"]
                possible = {232: [11, 17, 23], 393: [3, 7] if key == "result" else [12, 19],
                            394: [2, 8]}[code]
                expected[key] = dict(value=value, callee=declarations[target],
                                     target=_at(source, target, offset), possible=possible if value is None else [value])
            if ext == "java" and not dynamic:
                for key, site in roots.items():
                    asks.append(_request("summary-" + key, "scope-java", site, "int_summaries",
                                         contract={"intervals": []}))
            yield _case(ext, source, asks, policy, code, tag, truth, values=expected,
                        guard=tag if truth is None else None)


def freeze():
    """A new copy of each stream. Observation accepts only the question side."""
    questions, labels = zip(*(*_queries(), *_layers(), *_integers()), strict=True)
    require(len({q["id"] for q in questions}) == len(questions), "duplicate semantic requirement")
    return list(questions), list(labels)


def source_id(q):
    return digest([q["file"], q["source"]])


def population(questions):
    """Only one transport of identical text, even with two distinct policies."""
    inputs = {}
    for q in questions:
        uid = source_id(q)
        filename = "case" + uid[:20] + "." + q["file"].split(".")[-1]
        item = inputs.setdefault(filename, (uid, q["source"], []))
        require(item[:2] == (uid, q["source"]), "input filename collision")
        for request in q["requests"]:
            span = request["site"]["byteOffset"]
            anchor = [request["anchor"], span["start"], span["end"]]
            if anchor not in item[2]:
                item[2].append(anchor)
    return inputs
