"""Build static drawing exercises. The source strings are data only."""

import hashlib
import json
import re

_EXTENSIONS = {
    "java": "java", "javascript": "js", "typescript": "ts", "tsx": "tsx",
    "arkts": "ets", "python": "py", "go": "go", "rust": "rs", "c": "c", "cpp": "cpp",
}
_FAMILIES = {
    "calibration": ("offset", "local_sum", "reverse"),
    "heldout": ("helper_sum", "cascade", "fan_in"),
}
# Each pair of rows is two complete calls. A and B denote the drawing's
# horizontal and vertical coordinates, respectively.
_ROUTES = (
    ("literal-only", (("4", "2"), ("6", "3"))),
    ("parameter-component", (("A", "2"), ("6", "B"))),
    ("mixed", (("4", "2"), ("A", "B"))),
)
_TAG = re.compile(r"@([a-z]+|[0-9]+)@")


def _function(lang, name, args, body, value=False):
    """Render a function with scalar inputs and optional scalar result."""
    plain = ", ".join(args)
    if lang == "python":
        return f"def {name}({plain}):\n" + "".join(f"    {s}\n" for s in body)
    if lang == "rust":
        params = ", ".join(f"{a}: i32" for a in args)
        head = f"fn {name}({params})" + (" -> i32" if value else "")
    elif lang == "go":
        head = f"func {name}({plain} int)" + (" int" if value else "")
    elif lang == "javascript":
        head = f"function {name}({plain})"
    elif lang in ("typescript", "tsx", "arkts"):
        params = ", ".join(f"{a}: number" for a in args)
        head = f"function {name}({params}): " + ("number" if value else "void")
    else:
        params = ", ".join(f"int {a}" for a in args)
        prefix = "static " if lang == "java" else ""
        result = "int" if value else "void"
        head = f"{prefix}{result} {name}({params})"
    end = "" if lang == "go" else ";"
    return head + " {\n" + "".join(f"    {s}{end}\n" for s in body) + "}\n"


def _local(lang, name, expr):
    if lang == "go":
        return f"{name} := {expr}"
    prefix = {
        "python": "", "rust": "let ", "javascript": "const ",
        "typescript": "const ", "tsx": "const ", "arkts": "const ",
    }.get(lang, "int ")
    return f"{prefix}{name} = {expr}"


def _drawing(lang, family, routes, fault):
    # Tags are author annotations on contributing tokens only. They never
    # reach the source and are independent of the analyzer under evaluation.
    parts = []
    body = []
    if family == "offset":
        expr = "(u + @1@) + v"
    elif family == "local_sum":
        body.append(_local(lang, "width", "v + @3@"))
        expr = "width + (u + width)"
    elif family == "reverse":
        expr = "v + u"
    elif family == "helper_sum":
        parts.append(_function(lang, "blend", ["p", "q"], ["return p + (q + @2@)"], True))
        expr = "blend(v, u) + @1@"
    elif family == "cascade":
        body.append(_local(lang, "edge", "u + v"))
        expr = "(edge + @4@)"
    else:
        expr = "(u + v) + u"
    body.append(f"mark({expr})")
    if fault == "cycle":
        body.append("stroke(v, u)")
    parts.append(_function(lang, "stroke", ["u", "v"], body))
    entry = "stroke"
    if family in ("reverse", "cascade", "fan_in"):
        entry = "shade"
        calls = ["stroke(b, a + @2@)"]
        if family == "fan_in":
            calls.append("stroke(a + @3@, b)")
        parts.append(_function(lang, "shade", ["a", "b"], calls))
    if family == "cascade":
        entry = "outline"
        parts.append(_function(lang, entry, ["r", "s"], [
            _local(lang, "span", "s + @1@"), "shade(span, r)",
        ]))

    coords = {"A": "x", "B": "y"}
    args = [f"@{name}@" if any(key in row for row in routes) else name
            for key, name in coords.items()]
    lines = ["grid(x, y)"]
    for i, row in enumerate(routes):
        left, right = [coords.get(item, f"@{item}@") for item in row]
        if fault == "opaque" and i == 0:
            left = f"tint({left})"
        lines.append(f"{entry}({left}, {right})")
    if fault == "arity":
        lines.append(f"{entry}(x)")
    parts.append(_function(lang, "draw", args, lines))
    source = "\n".join(parts)
    if lang == "java":
        source = "class Sketch {\n" + "".join(
            "    " + line if line.strip() else line for line in source.splitlines(True)
        ) + "}\n"
    if lang == "go":
        source = "package sketch\n\n" + source
    comment = "#" if lang == "python" else "//"
    return f"{comment} 画布练习\n" + source


def _positions(template):
    buf = bytearray()
    spans = []
    cursor = 0
    for tag in _TAG.finditer(template):
        buf.extend(template[cursor:tag.start()].encode("utf-8"))
        pos = len(buf)
        buf.extend(tag[1].encode("utf-8"))
        spans.append([pos, len(buf)])
        cursor = tag.end()
    buf.extend(template[cursor:].encode("utf-8"))
    start = buf.index(b"mark(") + len(b"mark(")
    end = buf.rindex(b")", start, buf.index(b"\n", start))
    return buf.decode("utf-8"), start, end, spans


def cases():
    """Return a fresh, id-sorted list with half-open UTF-8 byte spans."""
    result = []
    for lang, ext in _EXTENSIONS.items():
        for split, families in _FAMILIES.items():
            for i, family in enumerate(families):
                for j in range(4):
                    protected = j == 3
                    fault = ("arity", "cycle", "opaque")[i] if protected else None
                    label, routes = _ROUTES[(j + i) % 3]
                    template = _drawing(lang, family, routes, fault)
                    source, start, end, spans = _positions(template)
                    key = f"border-{lang}-{split}-{4*i+j+1:02d}"
                    result.append({
                        "id": key, "language": lang, "file": f"Sketch.{ext}",
                        "source": source, "start": start, "end": end,
                        "expected": "unknown" if protected else label,
                        "leaves": None if protected else spans, "family": family,
                        "split": split, "group": "protection" if protected else "regular",
                    })
    return sorted(result, key=lambda row: row["id"])


def _digest(rows):
    raw = json.dumps(rows, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256((raw + "\n").encode("utf-8")).hexdigest()


def registration():
    rows = cases()
    keys = ("expected", "leaves")
    return {
        "cases": _digest(rows),
        "inputs": _digest([{k: v for k, v in row.items() if k not in keys} for row in rows]),
        "labels": _digest([{k: row[k] for k in ("id", *keys)} for row in rows]),
    }
