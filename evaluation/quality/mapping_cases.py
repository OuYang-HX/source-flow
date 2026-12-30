"""Original drawing conversions and an exhaustive paper oracle. No engine imports."""

from __future__ import annotations

from hashlib import sha256
from itertools import product
import json

LANG = {"py": "python", "js": "javascript", "ts": "typescript", "tsx": "tsx"}
SELECTORS = {
    "observe-" + ext: "function_definition" if ext == "py" else "function_declaration" for ext in LANG
}
NAMES = {1474: "closed-drawing-transformation-differs-at-required-integer-role"}
OPEN = frozenset((1474, lang) for lang in LANG.values())
BASE = "0c1460b3b053bd09be4ba668c12d1ac6e6a3b8fb58b3b1d8d77a4dd5be6df0c7"
_SAFE = 2**53 - 1
_NAMES = ("column", "row", "shade")
_DEST = ("west", "south", "ink")
_BOX = ((0, 2), (0, 2), (-1, 1))


def encoded(x):
    return (json.dumps(x, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode()


def digest(x):
    return sha256(encoded(x)).hexdigest()


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def _at(source, token, start=0):
    raw = source.encode()
    loc = raw.index(token.encode(), start)
    return dict(line=1 + raw[:loc].count(b"\n"), byteOffset=dict(start=loc, end=loc + len(token.encode())))


def _read(raw, py):
    # The source templates are only strings. No parser or evaluator is needed to generate the packet.
    if "." in raw and py:
        obj, key = raw.split(".")
        return f'{obj}["{key}"]'
    return raw


def _render(ext, names, locals_, entries, *, literal=None):
    py = ext == "py"
    prefix = "# 方格图\n" if py else "// 方格图\n"
    if py:
        header = "def arrange(tile):"
    else:
        annotation = "" if ext == "js" else ": { " + "; ".join(name + ": number" for name in names) + " }"
        header = "function arrange(tile" + annotation + ") {"
    line = prefix + header + "\n"
    decl = _at(line, "tile")
    indent = "    " if py else "  "
    local_sites = {}
    for name, rhs in locals_:
        begin = len(line.encode())
        atom = _read(rhs, py)
        line += indent + ("" if py else "const ") + name + " = " + atom + ("" if py else ";") + "\n"
        lhs = _at(line, name, begin)
        local_sites[name] = dict(declaration=lhs, value=_at(line, atom, lhs["byteOffset"]["end"]))
    line += indent + "return "
    begin = len(line.encode())
    fields = []
    if literal is None:
        keyed = entries[0][0] is not None
        display = "{" if keyed else "["
        for i, (name, rhs) in enumerate(entries):
            if i:
                display += ", "
            key = None
            if keyed:
                k = '"' + name + '"' if py else name
                key = _at(line + display + k, k, len((line + display).encode()))
                display += k + ": "
            value = _read(rhs, py)
            span = _at(line + display + value, value, len((line + display).encode()))
            fields.append(dict(key=key, value=span))
            display += value
        display += "}" if keyed else "]"
    else:
        display = literal
    line += display + ("" if py else ";\n}")
    q = dict(
        file="Sketch." + ext,
        source=line + "\n",
        site=_at(line, line[len(prefix) :]),
        fact="field_mapping",
        selector="observe-" + ext,
    )
    return q, dict(parameter=decl, expression=_at(line, display, begin)), fields, local_sites


def _role(i, path="", origin=None):
    return i, None, path.split(), origin


def _fixed(n, path="", origin=None):
    return None, n, path.split(), origin


def _lesson(
    family, entries, table, deviation, *, names=_NAMES, targets=_DEST, box=_BOX, locals_=(), role="value"
):
    require(len(table) == len(entries), "missing paper value")
    return dict(
        family=family,
        entries=entries,
        table=table,
        change=deviation,
        names=names,
        targets=targets,
        box=box,
        locals_=locals_,
        role=role,
    )


def _lessons():
    # Each hand row specifies a destination role, a distinct value origin and optional alias sites.
    a, b, c = _role(0), _role(1), _role(2)
    x, y, z = "tile.column", "tile.row", "tile.shade"
    normal = [("west", x), ("south", y), ("ink", z)]
    correct = [(0, a), (1, b), (2, c)]
    yield _lesson("renamed", normal, correct, False)
    yield _lesson("key-order", [("ink", z), ("west", x), ("south", y)], [(2, c), (0, a), (1, b)], False)
    swapped = [("south", x), ("ink", z), ("west", y)]
    cross = [(1, a), (2, c), (0, b)]
    yield _lesson("crossed", swapped, cross, True)
    yield _lesson("fixed-cross", swapped, cross, False, box=((2, 2), (2, 2), (-1, 1)))
    yield _lesson("fixed-unequal", swapped, cross, True, box=((2, 2), (3, 3), (-1, 1)))
    yield _lesson("reused", [("west", x), ("south", x), ("ink", z)], [(0, a), (1, a), (2, c)], True)

    steps = [("base", "tile"), ("level", "base.row"), ("band", "level"), ("edge", "base.column")]
    u = _role(0, "base edge", "edge")
    v = _role(1, "base level band", "level")
    w = _role(2, "base")
    yield _lesson(
        "local-copies",
        [("south", "band"), ("west", "edge"), ("ink", "base.shade")],
        [(1, v), (0, u), (2, w)],
        False,
        locals_=steps,
    )
    yield _lesson(
        "crossed-copies",
        [("west", "band"), ("south", "edge"), ("ink", "base.shade")],
        [(0, v), (1, u), (2, w)],
        True,
        locals_=steps,
    )
    constants = [("west", x), ("south", y), ("ink", "-1")]
    fixed = [(0, a), (1, b), (2, _fixed(-1))]
    yield _lesson("fixed-literal", constants, fixed, False, box=((0, 2), (0, 2), (-1, -1)))
    yield _lesson("narrowed", constants, fixed, True)
    yield _lesson(
        "local-literal",
        [("ink", z), ("south", y), ("west", "tip")],
        [(2, c), (1, b), (0, _fixed(2, "drop tip", "drop"))],
        True,
        locals_=[("drop", "2"), ("tip", "drop")],
    )

    seq = [(None, z), (None, x), (None, y)]
    yield _lesson("index-policy", seq, [(2, c), (0, a), (1, b)], False, targets=(1, 2, 0))
    yield _lesson("index-shift", seq, [(0, c), (1, a), (2, b)], True, targets=(0, 1, 2))
    yield _lesson(
        "index-copy",
        [(None, "band"), (None, "edge"), (None, "base.shade")],
        [(1, v), (0, u), (2, w)],
        False,
        targets=(1, 0, 2),
        locals_=steps,
    )
    yield _lesson(
        "index-repeat", [(None, x), (None, z), (None, z)], [(0, a), (1, c), (2, c)], True, targets=(0, 1, 2)
    )

    chain = [("lift0", x)] + [("lift" + str(i), "lift" + str(i - 1)) for i in range(1, 12)]
    yield _lesson(
        "alias-limit",
        [("west", "lift11"), ("south", y), ("ink", z)],
        [(0, _role(0, " ".join(s for s, _ in chain), "lift0")), (1, b), (2, c)],
        False,
        locals_=chain,
    )
    last = [("west", str(_SAFE)), ("south", y), ("ink", z)]
    maximum = [(0, _fixed(_SAFE)), (1, b), (2, c)]
    yield _lesson("safe-singleton", last, maximum, False, box=((_SAFE, _SAFE), (0, 2), (-1, 1)))
    yield _lesson("safe-adjacent", last, maximum, True, box=((_SAFE - 1, _SAFE), (0, 2), (-1, 1)))
    names = tuple("part" + str(i) for i in range(8))
    keys = tuple("panel" + str(i) for i in range(8))
    yield _lesson(
        "wide",
        [(keys[i], "tile." + names[i]) for i in reversed(range(8))],
        [(i, _role(i)) for i in reversed(range(8))],
        False,
        names=names,
        targets=keys,
        box=((0, 1),) * 8,
    )
    yield _lesson(
        "single", [("origin", x)], [(0, a)], False, names=("column",), targets=("origin",), box=((-2, 2),)
    )

    yield _lesson("missing", normal[:2], correct[:2], True, role="shape")
    yield _lesson("added", normal + [("hint", "1")], correct + [(None, _fixed(1))], True, role="shape")
    yield _lesson(
        "renamed-outside",
        [("west", x), ("south", y), ("hue", z)],
        [(0, a), (1, b), (None, c)],
        True,
        role="shape",
    )
    yield _lesson("short-output", seq[:2], [(2, c), (0, a)], True, role="shape", targets=(1, 2, 0))


def _guards(ext):
    py = ext == "py"
    x, y, z = (_read("tile." + name, py) for name in _NAMES)

    def record(expr):
        return '{"west": ' + expr + ', "south": ' + y + ', "ink": ' + z + "}"

    yield "unbound", record("extraTone"), []
    yield "outside-schema", record(_read("tile.tone", py)), []
    yield "mixed-expression", record(x + " + 0"), []
    yield "bool-literal", record("True" if py else "true"), []
    yield "nonintegral", record("1.5"), []
    yield "too-large", record(str(_SAFE + 1)), []
    yield "duplicate-key", '{"west": ' + x + ', "west": ' + y + ', "ink": ' + z + "}", []
    yield "spread", ("{**tile}" if py else "{...tile}"), []
    yield "computed", record('tile["col" + "umn"]'), []
    yield "nested", record("[" + x + "]"), []
    yield "wrong-shape", "[" + x + ", " + y + ", " + z + "]", []
    yield "shadow", record(x), [("tile", "tile")]
    steps = [("lift0", "tile.column")] + [("lift" + str(i), "lift" + str(i - 1)) for i in range(1, 13)]
    yield "over-limit", record("lift12"), steps
    if py:
        yield "attribute", record("tile.column"), []
        yield "rebind", record("weight"), [("weight", "tile.column"), ("weight", "tile.row")]
    else:
        yield "getter", "{get west() { return tile.column; }, south: tile.row, ink: tile.shade}", []
        yield "special-property", "{__proto__: tile, west: tile.column, south: tile.row, ink: tile.shade}", []
        yield "optional", record("tile?.column"), []


def _spec(names, targets, box):
    return dict(
        fields=[
            dict(source=name, target=target, range=list(interval))
            for name, target, interval in zip(names, targets, box, strict=True)
        ]
    )


def _oracle(lesson, locs, sites, bindings):
    # Compute the actual tuple output for every point in the paper box.
    table, box = lesson["table"], lesson["box"]
    domains = [range(lo, hi + 1) for lo, hi in box]
    seen = {t for t, _ in table if t is not None}
    missing = sorted(set(range(len(box))) - seen)
    rows = []
    for point in product(*domains):
        values = [point[i] if i is not None else n for _, (i, n, _, _) in table]
        rows.append((point, values))
    require(0 < len(rows) <= 256, "oversized classroom domain")
    witness = None
    for point, values in rows:

        def mark(reason, role, at):
            return dict(
                cause=reason,
                inputs=list(point),
                target=role,
                field=at,
                expected=point[role] if role is not None else None,
                actual=values[at] if at is not None else None,
            )

        if missing:
            witness = mark("missing", missing[0], None)
        for k, (role, _) in enumerate(table):
            if witness is None and role is None:
                witness = mark("extra", None, k)
        for role in range(len(box)):
            for k, (dest, _) in enumerate(table):
                if witness is None and role == dest and values[k] != point[role]:
                    witness = mark("value", role, k)
        if witness is not None:
            break
    fields = []
    for k, ((target, (index, constant, path, origin)), site) in enumerate(zip(table, sites, strict=True)):
        require((index is None) != (constant is None), "ambiguous term")
        if target is None:
            status = "extra"
        elif any(values[k] != point[target] for point, values in rows):
            status = "different"
        else:
            status = "same-role" if index == target else "equal-values"
        fields.append(
            dict(
                index=k,
                target=target,
                source=index,
                constant=constant,
                via=[bindings[s] for s in path],
                origin=bindings[origin]["value"] if origin else site["value"],
                preservation=status,
                **site,
            )
        )
    require(lesson["change"] is (witness is not None), "paper verdict conflict")
    return dict(
        complete=True,
        reasons=[],
        shape="record" if sites[0]["key"] else "sequence",
        comparison="different" if witness else "equivalent",
        fields=fields,
        missing=missing,
        witness=witness,
        **locs,
    ), len(rows)


def _items(ext):
    for case in _lessons():
        q, locs, sites, bindings = _render(ext, case["names"], case["locals_"], case["entries"])
        q["contract"] = _spec(case["names"], case["targets"], case["box"])
        expect, points = _oracle(case, locs, sites, bindings)
        main = case["role"] == "value"
        yield q, dict(
            cwe=1474 if main else None,
            family=case["family"],
            role=case["role"],
            changed=case["change"] if main else None,
            expect=expect,
            points=points,
        )
    for family, expr, locals_ in _guards(ext):
        q, *_ = _render(ext, _NAMES, locals_, None, literal=expr)
        q["contract"] = _spec(_NAMES, _DEST, _BOX)
        yield q, dict(cwe=None, family=family, role="unsupported", changed=None, expect=None, points=0)


def freeze():
    qs, ys = [], []
    for ext in LANG:
        for q, y in _items(ext):
            key = digest(q)
            qs.append(dict(q, id=key))
            ys.append(dict(y, id=key))
    require(len(qs) == len({q["id"] for q in qs}), "duplicate request")
    return qs, ys


def source_id(q):
    return digest([q["file"], q["source"]])


def population(questions):
    items = {}
    for q in questions:
        key = source_id(q)
        filename = "Sketch" + key[:20] + "." + q["file"].rsplit(".", 1)[1]
        loc = q["site"]["byteOffset"]
        entry = (key, q["source"], [[q["selector"], loc["start"], loc["end"]]])
        require(items.setdefault(filename, entry) == entry, "ambiguous input")
    return items
