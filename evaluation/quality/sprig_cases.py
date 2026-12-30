"""Source-only drawing exercises with hand-marked contributing tokens."""

import hashlib
import json
import re

_SUFFIX = dict(java="java", python="py", javascript="js", typescript="ts",
               tsx="tsx", arkts="ets", c="c", cpp="cpp", go="go", rust="rs")

# Each entry contains helper return expressions, local initializers, and a
# call argument. Mark contributing *occurrences*, including in helper bodies.
# Mark the declaration of width or height separately in the parameter field.
# Helper signatures are shift(a,b) followed by blend(x,y).
_CALIBRATION = (
    ("", (), (), "«@3 + @3»"),
    ("width", (), (), "«(width + @4)»"),
    ("", (), ("@2",), "«(base + base) + @7»"),
    ("height", (), ("height + @8",), "«base + @1»"),
    ("", ("b + @5",), (), "«shift(width, @6)»"),
    ("width", ("a + a",), (), "«shift(width, 3)»"),
    ("height", ("(b + @1) + b",), (), "«(shift(2, height))»"),
    ("", ("@9",), (), "«shift(width, height) + @3»"),
    ("", ("a + b",), ("@5 + @2",), "«shift(base, @2)»"),
    ("width height", ("a + (b + @3)",), ("width",), "«shift(height, base)»"),
    ("height", ("a",), (), "«@7 + shift(height, width)»"),
    ("", ("a + @2",), ("@4",), "«(shift(base, height) + base)»"),
    (None, (), (), "«width» + 2"),
    (None, (), (), "«remote(width)»"),
    (None, (), (), "«height * 3»"),
)

_HELDOUT = (
    ("", ("a + @1", "shift(y, x)"), (), "«blend(width, @4)»"),
    ("height", ("b + b", "shift(x, y) + @8"), (), "«blend(2, height)»"),
    ("width", ("a + b", "shift(x, x)"), (), "«(blend(width, 5) + @9)»"),
    ("", ("b", "y + shift(x, @2)"), (), "«blend(height, @2)»"),
    ("", ("@3 + @3", "shift(y, x) + shift(x, y)"), (), "«blend(width, height)»"),
    ("width height", ("a", "shift(x, 3) + shift(y, 4)"), (), "«blend(height, width)»"),
    ("", ("a + (b + @2)", "shift(@4, y)"), ("@1", "base + base"),
     "«blend(height, edge) + base»"),
    ("width", ("b + @6", "shift(x, y) + y"), ("width", "base + @2"),
     "«(blend(height, edge))»"),
    ("height", ("b", "shift(x, @1)"), ("height + @5", "base"),
     "«edge + blend(width, height)»"),
    ("", ("a + a", "shift(x, y) + @7"), ("@4", "height + 2"),
     "«blend(base, edge) + blend(base, width)»"),
    ("", ("b + @5", "(shift(x, y) + @6)"), ("width", "base + height"),
     "«@2 + (blend(edge, @1) + @2)»"),
    ("width height", ("a + b", "shift(y, @3) + x"), ("height", "base + width"),
     "«blend(edge, base) + blend(@4, edge)»"),
    (None, ("a + b", "shift(y, x)"), (), "1 + «blend(width, height)»"),
    (None, ("a",), (), "«3 + remote(height, width)»"),
    (None, ("b + 1",), ("width", "base + 4"), "«(edge + 1) * height»"),
)


def _function(lang, name, params, result, locals_=()):
    typed = lang in ("typescript", "tsx", "arkts")
    prefix = ""
    if lang == "python":
        head, tail, terminator, decl = f"def {name}({', '.join(params)}):", "", "", ""
    else:
        prefix = "    " if lang == "java" else ""
        terminator = "" if lang == "go" else ";"
        decl = "int "
        if lang == "go":
            signature = f"func {name}({', '.join(p + ' int' for p in params)}) int"
            decl = "var "
        elif lang == "rust":
            signature = f"fn {name}({', '.join(p + ': i32' for p in params)}) -> i32"
            decl = "let "
        elif typed or lang == "javascript":
            suffix = ": number" if typed else ""
            signature = f"function {name}({', '.join(p + suffix for p in params)}){suffix}"
            decl = "const "
        else:
            modifier = "static " if lang == "java" else ""
            signature = f"{modifier}int {name}({', '.join('int ' + p for p in params)})"
        head, tail = prefix + signature + " {", prefix + "}\n"
    body = [f"{decl}{key} = {value}" for key, value in zip(("base", "edge"), locals_)]
    body.append(f"return {result}")
    return head + "\n" + "".join(prefix + "    " + s + terminator + "\n" for s in body) + tail


def _render(lang, params, helpers, locals_, argument):
    functions = [_function(lang, "draw", ("size",), "size")]
    for (name, args), result in zip((("shift", ("a", "b")), ("blend", ("x", "y"))), helpers):
        functions.append(_function(lang, name, args, result))
    names = [("@" if p in (params or "").split() else "") + p for p in ("width", "height")]
    functions.append(_function(lang, "paint", names, f"draw({argument})", locals_))
    source = "\n".join(functions)
    if lang == "java":
        return "class Sketch {\n" + source + "}\n"
    if lang == "go":
        return "package sketch\n\n" + source
    return source


def _unmark(marked):
    data = bytearray()
    leaves = []
    cursor = 0
    for token in re.finditer(r"«|»|@(width|height|[0-9]+)", marked):
        data.extend(marked[cursor:token.start()].encode())
        cursor = token.end()
        if token[0] == "«":
            start = len(data)
        elif token[0] == "»":
            end = len(data)
        else:
            left = len(data)
            data.extend(token[1].encode())
            leaves.append([left, len(data)])
    data.extend(marked[cursor:].encode())
    return data.decode(), start, end, leaves


def cases():
    rows = []
    for split, family, specs in (("calibration", "single-stage", _CALIBRATION),
                                 ("heldout", "composed", _HELDOUT)):
        for lang, suffix in _SUFFIX.items():
            for i, spec in enumerate(specs, 1):
                params = spec[0]
                source, start, end, leaves = _unmark(_render(lang, *spec))
                protected = params is None
                expected = "parameter-component" if params else "literal-only"
                rows.append(dict(
                    id=f"sprig-{lang}-{split}-{i:02}", family=f"{family}-{i:02}", language=lang,
                    split=split, group="protection" if protected else "regular",
                    file=f"Sketch.{suffix}", source=source, start=start, end=end,
                    expected="unknown" if protected else expected,
                    leaves=None if protected else leaves,
                ))
    return sorted(rows, key=lambda row: row["id"])


def _digest(value):
    payload = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256((payload + "\n").encode()).hexdigest()


def registration():
    rows = cases()
    inputs = [{k: v for k, v in row.items() if k not in ("expected", "leaves")} for row in rows]
    labels = [{k: row[k] for k in ("id", "expected", "leaves")} for row in rows]
    return dict(cases=_digest(rows), inputs=_digest(inputs), labels=_digest(labels))
