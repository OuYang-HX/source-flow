"""Deterministic drawing exercises. No source evaluation or solver imports."""

import hashlib
import json
from collections import Counter


_EXT = dict(python="py", javascript="js", typescript="ts", tsx="tsx",
            arkts="ets", java="java")


# Each oracle describes the drawing separately from the program templates.
# A missing oracle denotes an opaque dependency.
_RECORD = (
    ("border", 1, lambda a: "ink"),
    ("wash", 1, lambda a: "sky" if a else "ink"),
    ("copy", 1, lambda a: "ink"),
    ("panel", 2, lambda a, b: "sun" if a and b else "ink"),
    ("reset", 1, lambda a: "fog"),
    ("prefix", 2, lambda a, b: ("sky" if a else "ink") + ("sun" if b else "fog")),
    ("rotate", 2, lambda a, b: "sun" if a == b else "ink"),
    ("mirror", 1, lambda a: "sky"),
    ("overlay", 2, lambda a, b: "fog" if b else ("sky" if a else "ink")),
    ("mask", 2, lambda a, b: None if a else "ink"),
    ("stamp", 2, lambda a, b: ("sky" if a else "ink") + ("ink" if b else "sky")),
    ("pair", 1, lambda a: "inksky"),
    ("remote", 1, None),
    ("shared", 1, None),
    ("mutate", 1, None),
)

_RETURN = (
    ("identity", 1, lambda a: "sky" if a else "ink"),
    ("trim", 1, lambda a: "fog"),
    ("join", 2, lambda a, b: ("sun" if b else "fog") + ("sky" if a else "ink")),
    ("twins", 1, lambda a: "sky"),
    ("double", 1, lambda a: "sunsun" if a else "fogfog"),
    ("caption", 1, lambda a: "ink"),
    ("reverse", 2, lambda a, b: "sky" if a != b else "fog"),
    ("fringe", 1, lambda a: "inksky"),
    ("line", 2, lambda a, b: None if b else ("ink" if a else "sky")),
    ("echo", 1, lambda a: "fog"),
    ("gate", 3, lambda a, b, c: "sun" if a and b and c else "sky"),
    ("tile", 2, lambda a, b: "fogsky"),
    ("fetch", 1, None),
    ("palette", 1, None),
    ("filter", 1, None),
)


def _choose(lang, flag, yes, no):
    if lang == "python":
        return f"({yes} if {flag} else {no})"
    return f"({flag} ? {yes} : {no})"


def _record(lang, key):
    pick = lambda flag, x, y: _choose(lang, flag, x, y)
    first = 'Paint p = {ink, fog}'
    second = 'Paint q = {sun, sky}'
    select = 'Paint r = ' + pick('a', 'p', 'q')
    return [first] + {
        "border": ['a|p.edge = "sky"', 'text tone = p.fill'],
        "wash": ['Paint r = p', 'a|r.fill = "sky"', 'text tone = p.fill'],
        "copy": ['text tone = p.fill', 'a|p.fill = "sky"'],
        "panel": [second, 'a|p = q', 'text tone = ' + pick('b', 'p.fill', '"ink"')],
        "reset": ['a|p.fill = "sun"', 'p.fill = p.edge', 'text tone = p.fill'],
        "prefix": [second, 'a|p.fill = q.edge', 'b|p.edge = q.fill',
                   'text tone = p.fill + p.edge'],
        "rotate": [second, select, 'Paint s = ' + pick('a', 'q', 'p'),
                   'b|r = s', 'text tone = r.fill'],
        "mirror": [second, select, 'r.fill = "sky"',
                   'text tone = ' + pick('a', 'p.fill', 'q.fill')],
        "overlay": [second, 'Paint r = p', 'a|r = q', 'b|r.edge = "fog"',
                    'text tone = ' + pick('a', 'q.edge', 'p.fill'),
                    'b|tone = r.edge'],
        "mask": [second, 'a|return "skip"', 'b|q = p', 'a|q.fill = "sun"',
                 'text tone = p.fill'],
        "stamp": [second, 'a|p.fill = q.edge', 'b|q.edge = "ink"',
                  'text tone = p.fill + q.edge'],
        "pair": [second, 'Paint r = p', 'a|p = q', 'text tone = r.fill + q.edge'],
        "remote": ['a|p.fill = brush()', 'text tone = p.fill'],
        "shared": ['a|p = palette', 'text tone = p.edge'],
        "mutate": ['Paint r = p', 'a|repaint(r)', 'text tone = p.fill'],
    }[key]


def _helper(lang, key):
    pick = lambda flag, x, y: _choose(lang, flag, x, y)
    shade = 'text x = ' + pick('a', '"sky"', '"ink"')
    tint = 'text y = ' + pick('b', '"sun"', '"fog"')
    choice = pick('flag', 'u', 'v')
    # Formal names starting with f are Boolean.
    return {
        "identity": ("u", "u", [shade, 'text tone = draw(x)']),
        "trim": ("u v", "v", [shade, 'text tone = draw(x, "fog")']),
        "join": ("u v", "v + u", [shade, tint, 'text tone = draw(x, y)']),
        "twins": ("flag u v", choice, ['text tone = draw(a, "sky", "sky")']),
        "double": ("u", "u + u", ['text x = ' + pick('a', '"sun"', '"fog"'),
                                  'text tone = draw(x)']),
        "caption": ("flag", '"ink"', ['text tone = draw(a)']),
        "reverse": ("u flag v", choice, ['text x = ' + pick('a', '"fog"', '"sky"'),
                                        'text y = ' + pick('a', '"sky"', '"fog"'),
                                        'text tone = draw(x, b, y)']),
        "fringe": ("u flag", pick('flag', 'u + "sky"', '"ink" + u'),
                   [shade, 'text tone = draw(x, ' + pick('a', 'false', 'true') + ')']),
        "line": ("flag", pick('flag', '"ink"', '"sky"'),
                 ['b|return "skip"', 'text tone = draw(a)']),
        "echo": ("u v flag", choice, [shade, 'text y = draw(x, "fog", a)',
                                      'text tone = draw("fog", y, a)']),
        "gate": ("flag first u", pick('flag', pick('first', 'u', '"sky"'), '"sky"'),
                 ['text x = ' + pick('c', '"sun"', '"sky"'), 'text tone = draw(a, b, x)']),
        "tile": ("u v flag", pick('flag', 'u + v', '"fogsky"'),
                 [tint, 'b|y = "fog"', 'text tone = draw(y, "sky", a)']),
        "fetch": ("u", "brush(u)", [shade, 'text tone = draw(x)']),
        "palette": ("flag u", pick('flag', 'palette.fill', 'u'),
                    ['text tone = draw(a, "fog")']),
        "filter": ("u", 'u + "sky"', [shade, 'text tone = draw(filterInk(x))']),
    }[key]


def _function(lang, name, args, statements):
    py = lang == "python"
    java = lang == "java"
    typed = lang in ("typescript", "tsx", "arkts")
    params = []
    for arg in args:
        boolean = name == "paint" or arg.startswith("f")
        if java:
            params.append(("boolean " if boolean else "String ") + arg)
        elif typed:
            params.append(arg + (": boolean" if boolean else ": string"))
        else:
            params.append(arg)
    signature = name + "(" + ", ".join(params) + ")"
    if py:
        header = "def " + signature + ":"
    elif java:
        header = "static String " + signature + " {"
    else:
        header = "function " + signature + (": string" if typed else "") + " {"
    lines = [header]
    for statement in statements:
        guard, _, line = statement.rpartition("|")
        for tag in ("Paint", "text"):
            if line.startswith(tag + " "):
                var, expr = line[len(tag) + 1:].split(" = ")
                if java:
                    var = "String " + var
                elif not py:
                    kind = "string" if tag == "text" else tag
                    var = "let " + var + (": " + kind if typed else "")
                line = var + " = " + expr
        for fill, edge in (("ink", "fog"), ("sun", "sky")):
            literal = ('{"fill": "' if py else '{fill: ') + ('' if py else '"')
            literal += fill + ('", "edge": "' if py else '", edge: "') + edge + '"}'
            line = line.replace("{" + fill + ", " + edge + "}", literal)
        if py:
            line = line.replace(".fill", '["fill"]').replace(".edge", '["edge"]')
            line = line.replace("false", "False").replace("true", "True")
        else:
            line += ";"
        if guard:
            lines.append("    " + (f"if {guard}:" if py else f"if ({guard}) {{"))
            lines.append("        " + line)
            if not py:
                lines.append("    }")
        else:
            lines.append("    " + line)
    if not py:
        lines.append("}")
    return "\n".join(lines)


def _source(lang, model, key, n):
    parts = []
    if model == "record-text":
        if lang in ("typescript", "tsx", "arkts"):
            parts.append("interface Paint {\n    fill: string;\n    edge: string;\n}")
        body = _record(lang, key)
    else:
        args, expr, body = _helper(lang, key)
        parts.append(_function(lang, "draw", args.split(), ["return " + expr]))
    parts.append(_function(lang, "paint", "abcd"[:n], body + ["return tone"]))
    source = "\n\n".join(parts)
    if lang == "java":
        source = "class Folio {\n    " + source.replace("\n", "\n    ") + "\n}"
    return ("# " if lang == "python" else "// ") + "色彩\n" + source + "\n"


def cases():
    rows = []
    for model, families in (("record-text", _RECORD), ("return-text", _RETURN)):
        for lang, ext in _EXT.items():
            if lang == "java" and model == "record-text":
                continue
            for i, (key, n, oracle) in enumerate(families):
                source = _source(lang, model, key, n)
                start = source.encode("utf-8").rindex(b"tone")
                outputs = None
                expected = "unknown"
                if oracle is not None:
                    outputs = [oracle(*(bool(k & (1 << j)) for j in range(n)))
                               for k in range(1 << n)]
                    expected = "fixed" if len(set(outputs) - {None}) == 1 else "varies"
                rows.append(dict(
                    id=f"{model}-{lang}-{key}", model=model, family=key,
                    language=lang, file="Folio." + ext, source=source,
                    start=start, end=start + 4,
                    split="calibration" if i < 6 or i == 12 else "heldout",
                    group="regular" if oracle else "protection",
                    inputs=n, expected=expected, outputs=outputs,
                ))
    return rows


def _digest(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256((data + "\n").encode("utf-8")).hexdigest()


def registration():
    rows = cases()
    inputs = [{k: v for k, v in row.items() if k not in ("expected", "outputs")}
              for row in rows]
    labels = [{k: row[k] for k in ("id", "expected", "outputs")} for row in rows]
    fields = ("model", "language", "split", "group", "expected")
    counts = Counter(tuple(row[k] for k in fields) for row in rows)
    return dict(count=len(rows), cases_sha256=_digest(rows), inputs_sha256=_digest(inputs),
                labels_sha256=_digest(labels),
                strata=[dict(zip(fields, key), count=n) for key, n in sorted(counts.items())])
