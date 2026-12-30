"""Fixed teaching requirements, source texts, and a separate paper oracle.

No parser or engine import. Every selector is a complete written node.
"""
from __future__ import annotations

from hashlib import sha256
from itertools import product
import json

LANGUAGES = {"java": "java", "go": "go", "py": "python", "ts": "typescript", "tsx": "tsx",
             "ets": "arkts", "cpp": "cpp", "js": "javascript", "c": "c", "rs": "rust"}
_DECISIONS = ("java", "py", "go", "cpp", "ts", "tsx", "ets")
SELECTORS = {"probe-" + ext: {"java": "method_invocation", "py": "call"}.get(ext, "call_expression")
             for ext in LANGUAGES}
SELECTORS.update({"leaf-" + ext: "return_statement" for ext in _DECISIONS})
SELECTORS.update({"member-java": "method_declaration", "change-java": "assignment_expression"})
NAMES = {474: "paired-platform-implementation-values-on-declared-domain",
         670: "all-traversals-of-one-reachable-decision-path-disagree",
         1058: "two-overlapping-volatile-field-updates-differ-from-serial"}


def encoded(data):
    return (json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def digest(data):
    return sha256(encoded(data)).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def _at(source, token, start=0):
    raw = source.encode()
    lo = raw.index(token.encode(), start)
    return dict(line=1 + raw[:lo].count(b"\n"), byteOffset=dict(start=lo, end=lo + len(token.encode())))


def _item(code, family, policy, pieces, expected, *, detail=None):
    parts, labels = zip(*pieces, strict=True)
    q = dict(parts=list(parts), policy=policy)
    key = digest(q)
    return dict(q, id=key), dict(id=key, cwe=code, family=family, changed=expected,
                                 parts=list(labels), detail=detail)


def _header(ext, name, params, *, booleans=False):
    kind = ("boolean" if ext in {"java", "ts", "tsx", "ets"} else "bool") if booleans else "int"
    if ext == "py":
        args = ", ".join(p + (": bool" if booleans else "") for p in params)
        return f"def {name}({args}):"
    if ext in {"ts", "tsx", "ets", "js"}:
        suffix = (": boolean" if booleans else ": number") if ext != "js" else ""
        args = ", ".join(p + suffix for p in params)
        result = ": number" if ext != "js" else ""
        return f"function {name}({args}){result} {{"
    if ext == "go":
        args = ", ".join(p + " " + kind for p in params)
        return f"func {name}({args}) int {{"
    if ext == "rs":
        args = ", ".join(p + ": i32" for p in params)
        return f"fn {name}({args}) -> i32 {{"
    args = ", ".join(kind + " " + p for p in params) or ("void" if ext in {"c", "cpp"} else "")
    scope = "static " if ext == "java" else ""
    return f"{scope}int {name}({args}) {{"


def _finish(ext):
    return "" if ext == "py" else "\n}"


def _return(ext, expression):
    return "return " + str(expression) + ("" if ext in ("go", "py") else ";")


def _branch(ext, flag):
    if ext == "py":
        return f"if {flag}:"
    if ext == "go":
        return f"if {flag} {{"
    return f"if ({flag}) {{"


def _write(ext, function, name, rows):
    """All rows are independent call sites. The text never invokes a root."""
    source = ("# 格尺\n" if ext == "py" else "// 格尺\n")
    source += {"go": "package brush\n\n", "java": "class Chart {\n"}.get(ext, "")
    source += function + "\n"
    args, sites = [], []
    for i, values in enumerate(rows):
        def token(v):
            return str(v).lower() if type(v) is bool and ext != "py" else str(v)
        parts = [token(v) for v in values]
        call = name + "(" + ", ".join(parts) + ")"
        start = len(source.encode())
        source += "\n" + _header(ext, "sample" + str(i), []) + "\n    " + _return(ext, call) + _finish(ext) + "\n"
        loc = _at(source, call, start)
        sites.append(dict(anchor="probe-" + ext, site=loc, role="call"))
        cursor = loc["byteOffset"]["start"] + len(name) + 1
        actuals = []
        for value, written in zip(values, parts, strict=True):
            where = _at(source, written, cursor)
            actuals.append(dict(value=value, site=where))
            cursor = where["byteOffset"]["end"]
        args.append(actuals)
    if ext == "java":
        source += "}\n"
    return (dict(file="Chart." + ext, source=source, requests=sites),
            dict(target=_at(source, function), arguments=args))


def _metric(ext, version, args):
    # Tables were evaluated by hand for argument values 0 through 4.
    table = {
        "base": ("n * 6 + 2", [2, 8, 14, 20, 26]),
        "equal": ("(n + n) * 3 + 2", [2, 8, 14, 20, 26]),
        "padding": ("n * 6 + 4", [4, 10, 16, 22, 28]),
        "reversed": ("26 - n * 6", [26, 20, 14, 8, 2]),
        "endpoint": ("n * 6 + 2", [2, 8, 14, 20, 27]),
        "outside": ("n * 6 + 2", [2, 8, 14, 20, 26]),
    }
    expression, values = table[version]
    function = _header(ext, "span", ["n"])
    if version in ("endpoint", "outside"):
        guard = "n == 4" if version == "endpoint" else "n == 5"
        function += "\n    " + _branch(ext, guard) + "\n        " + _return(ext, 27)
        if ext != "py":
            function += "\n    }"
    function += "\n    " + _return(ext, expression) + _finish(ext)
    part, label = _write(ext, function, "span", [[i] for i in args])
    label["results"] = [values[i] for i in args]
    return part, label


def _platforms():
    # A and B are two explicit classroom implementations of one operation.
    # Align by actual scalar argument, never by observation order or union.
    for ext in LANGUAGES:
        for family, left, right, expected in (
            ("units", "base", "padding", True),
            ("permutation", "base", "reversed", True),
            ("single-input", "equal", "endpoint", True),
            ("same-rule", "base", "equal", False),
            ("outside-range", "base", "outside", False),
            ("reordered", "base", "equal", False),
            ("other-operation", "base", "padding", None),
            ("other-unit", "base", "reversed", None),
            ("missing-input", "base", "equal", None),
        ):
            args = [0, 1, 2, 3, 4]
            other = {"missing-input": args[:-1], "reordered": [4, 2, 0, 1, 3]}.get(family, args)
            parts = [_metric(ext, left, args), _metric(ext, right, other)]
            pair = []
            for i, (part, label) in enumerate(parts):
                pair.append(dict(profile=["Slate-1", "Paper-2"][i], declaration=label["target"],
                                 operation="width" if i and family == "other-operation" else "extent",
                                 unit="grid" if i and family == "other-unit" else "dot"))
            yield _item(474, family, dict(kind="platform", implementations=pair, domain=args), parts, expected)


def _routes():
    # Boolean declaration order is also the row order, with the first
    # parameter as the most significant bit. Only the middle leaf is selected.
    domain = list(product((False, True), repeat=3))
    plan_a = [31, 31, 31, 31, 46, 46, 73, 73]
    plan_b = [31, 31, 53, 73, 31, 31, 53, 73]
    routes = {
        "a": ("wide", "tall", [4, 5], [31, 31, 31, 31, None, None, 73, 73]),
        "b": ("tall", "dark", [2, 6], [31, 31, None, 73, 31, 31, None, 73]),
        "none": ("wide", "wide", [], [31, 31, 31, 31, 73, 73, 73, 73]),
    }
    for ext in _DECISIONS:
        for family, route, middle, required, verdict, detail in (
            ("both-off", "a", 41, plan_a, True, "always"),
            ("other-axis", "b", 49, plan_b, True, "always"),
            ("aligned", "a", 46, plan_a, False, "never"),
            ("last-bit", "a", 46, [31, 31, 31, 31, 46, 48, 73, 73], False, "mixed"),
            ("different-path", "b", 53, [30, 30, 53, 73, 30, 30, 53, 73], False, "never"),
            ("empty-path", "none", 46, plan_a, None, "unreachable"),
            ("ambiguous-leaf", "a", 31, plan_a, None, "ambiguous"),
            ("incomplete-table", "b", 49, plan_b[:-1], None, "incomplete"),
        ):
            outer, inner, reached, outcomes = routes[route]
            params = ["wide", "tall", "dark"]
            fn = _header(ext, "choose", params, booleans=True)
            fn += "\n    " + _branch(ext, outer) + "\n        " + _branch(ext, inner)
            fn += "\n            " + _return(ext, 73)
            if ext != "py":
                fn += "\n        }"
            fn += "\n        " + _return(ext, middle)
            if ext != "py":
                fn += "\n    }"
            fn += "\n    " + _return(ext, 31) + _finish(ext)
            part, label = _write(ext, fn, "choose", domain)
            source = part["source"]
            cursor = 0
            leaves = []
            for i, value in enumerate((73, middle, 31)):
                site = _at(source, _return(ext, value), cursor)
                arg = _at(source, str(value), site["byteOffset"]["start"])
                cursor = site["byteOffset"]["end"]
                req = dict(anchor="leaf-" + ext, site=site, role="return")
                if i == 1:
                    req["contract"] = dict(events=[dict(**site["byteOffset"], next=[1, 1])],
                                           initial=0, allowed=[1], phase="after")
                part["requests"].append(req)
                leaves.append(dict(site=arg, value=value))
            label.update(leaves=leaves, parameters=[_at(source, p) for p in params], reached=reached,
                         results=[middle if v is None else v for v in outcomes])
            policy = dict(kind="decision", expected=required)
            yield _item(670, family, policy, [(part, label)], verdict, detail=detail)


def _overlaps():
    # Two calls to the same method. The two numbers after the operand are
    # the hand-computed serial and both-read-first outcomes on the field.
    for name, start, op, n, twice, once, verdict in (
        ("accumulate", 3, "+=", 2, 7, 5, True),
        ("shrink", 13, "-=", 4, 5, 9, True),
        ("double", 3, "*=", 2, 12, 6, True),
        ("toggle", 5, "^=", 2, 5, 7, True),
        ("clear", 5, "&=", 2, 0, 0, False),
        ("combine", 5, "|=", 2, 7, 7, False),
        ("zero-fixed", 0, "*=", 2, 0, 0, False),
        ("zero-step", 3, "+=", 0, 3, 3, False),
        ("shadow", 3, "+=", 2, 3, 3, False),
        ("qualified", 3, "+=", 2, 7, 5, True),
        ("missing-entry-model", 3, "+=", 2, 7, 5, None),
        ("unconfirmed-observers", 5, "^=", 2, 5, 7, None),
        ("plain-field", 3, "+=", 2, 7, 5, None),
        ("synchronized", 3, "+=", 2, None, None, None),
    ):
        mods = "static " + ("" if name == "plain-field" else "volatile ")
        method = "static " + ("synchronized " if name == "synchronized" else "") + "void nudge() {\n"
        if name in ("shadow", "qualified"):
            method += "    int offset = 11;\n"
        expression = ("Chart." if name == "qualified" else "") + f"offset {op} {n}"
        method += f"    {expression};\n  }}"
        source = f"// 图层\nclass Chart {{\n  {mods}int offset = {start};\n  {method}\n}}\n"
        member, change = _at(source, method), _at(source, expression)
        base = change["byteOffset"]["start"]
        calls = [dict(site=member, anchor="member-java", role="field"),
                 dict(site=change, anchor="change-java", role="update")]
        part = dict(file="Chart.java", source=source, requests=calls)
        label = dict(field=_at(source, "offset"), initial=_at(source, str(start)), start=start,
                     target=_at(source, "offset", base), method=_at(source, "nudge"),
                     operator=_at(source, op, base), op=op, rhs=_at(source, str(n), base), operand=n,
                     stores=name != "shadow", qualified=name == "qualified", volatile=name != "plain-field",
                     local=_at(source, "offset", member["byteOffset"]["start"])
                     if name in ("shadow", "qualified") else None,
                     serial=twice, overlapping=once)
        policy = dict(kind="overlap", entries=None if name == "missing-entry-model" else 2,
                      finalOnly=None if name == "unconfirmed-observers" else True,
                      field=label["field"], schedule="all-read-before-own-write-shuffles")
        yield _item(1058, name, policy, [(part, label)], verdict)


def freeze():
    questions, labels = zip(*(*_platforms(), *_routes(), *_overlaps()), strict=True)
    require(len(set(q["id"] for q in questions)) == len(questions), "duplicate contract")
    return list(questions), list(labels)


def source_id(part):
    return digest([part["file"], part["source"]])


def population(questions):
    inputs = {}
    for q in questions:
        for part in q["parts"]:
            uid = source_id(part)
            filename = "piece" + uid[:20] + "." + part["file"].rsplit(".", 1)[1]
            row = inputs.setdefault(filename, (uid, part["source"], []))
            require(row[:2] == (uid, part["source"]), "duplicate file identity")
            for req in part["requests"]:
                pos = req["site"]["byteOffset"]
                item = [req["anchor"], pos["start"], pos["end"]]
                if item not in row[2]:
                    row[2].append(item)
    return inputs
