"""Independent, source-only Java call-string benchmark. See allocation_oracle.md."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from hashlib import sha256
import json
from pathlib import Path
import re
import secrets
from time import perf_counter_ns


# No engine imports here. Only run() below can ask for observations.
_FACTS = ("contexts", "allocation_contexts")
_READS = ("first", "second", "expression")
_STRATA = (
    "direct", "parentheses", "local", "parallel", "relay", "transport", "gates",
    "boolean", "ownership", "overload", "static", "open", "other", "mixed", "pressure",
)


def _check(condition, message):
    if not condition:
        raise ValueError(message)


def _encode(value):
    return (json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n").encode()


def _digest(value):
    return sha256(_encode(value)).hexdigest()


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path, value):
    with path.open("xb") as handle:
        handle.write(_encode(value))
    return _digest(value)


def _mark(name, text):
    return f"«{name}»{text}«/{name}»"


def _render(file, marked, spans):
    """Erase author marks. Count source bytes and lines without a parser."""
    source, stack = [], []
    offset, line = 0, 1
    for token in re.split(r"(«/?[a-zA-Z0-9_]+»)", marked):
        if token.startswith("«/"):
            key, start, first = stack.pop()
            _check(key == token[2:-1] and start < offset and key not in spans, "bad annotated span")
            spans[key] = dict(file=file, line=first, byteOffset=dict(start=start, end=offset))
        elif token.startswith("«"):
            stack.append((token[1:-1], offset, line))
        else:
            source.append(token)
            line += token.count("\n")
            offset += len(token.encode())
    _check(not stack, "unclosed span")
    return "".join(source)


def _params(key, a, b, *, boolean=False):
    return f"int {_mark(key + '_a', a)}, {'boolean' if boolean else 'int'} {_mark(key + '_b', b)}"


def _call(key, receiver, method, a, b):
    args = f"{_mark(key + '_x', a)}, {_mark(key + '_y', b)}"
    return _mark(key, f"{receiver}{method}({args})")


def _receiver(owner, form):
    """Return a local declaration prefix and the call receiver, including its dot."""
    fresh = f"new {owner}()"
    if form == "static":
        return "", owner + "."
    if form == "new":
        return "", fresh + "."
    if form in ("once", "twice", "deep"):
        n = {"once": 1, "twice": 2, "deep": 5}[form]
        return "", "(" * n + fresh + ")" * n + "."
    if form == "split":
        return "", f"(\n            ({fresh})\n        )."
    if form == "plain":
        return f"{owner} brush = {fresh}; ", "brush."
    if form == "fixed":
        return f"final {owner} brush = {fresh}; ", "brush."
    if form == "copy":
        return f"{owner} base = {fresh}; {owner} brush = base; ", "brush."
    if form == "nested":
        return f"final {owner} brush = (({fresh})); ", "((brush))."
    if form == "copies":
        return f"final {owner} base = {fresh}; {owner} pen = base; final {owner} brush = pen; ", "brush."
    if form == "wrap":
        return f"{owner} brush = ({fresh}); ", "(brush)."
    raise ValueError("receiver form")


@dataclass
class _Sheet:
    group: str
    i: int
    variation: int
    leaf: str = "Tile"
    mode: str = "closed"
    # Each row contains calls from inner to outer, the pairs to bind at each
    # step, and the pair at the selected method. None means a skipped site.
    rows: list = field(default_factory=list)
    members: dict = field(default_factory=dict)
    headers: dict = field(default_factory=dict)
    other: dict = field(default_factory=dict)

    def add(self, owner, method):
        self.members.setdefault(owner, []).append("    " + method)

    def entry(self, body, name="draw", *, instance=False, owner="Canvas"):
        prefix = "" if instance else "static "
        self.add(owner, f"{prefix}int {name}() {{ {body} }}")

    def trace(self, edges, result):
        self.rows.append((edges, result))

    def leaf_method(self):
        i = self.i
        first, second = _mark("first", "x"), _mark("second", "y")
        boolean = self.group == "boolean"
        params = _params("target", "x", "y", boolean=boolean)
        if boolean:
            expr = f"{first} + ({second} ? 5 : 2)"
        else:
            expr = f"{first} * {2 + i % 3} - {second}"
        gate = "if (x <= y) return 0; " if self.group == "gates" and i in (0, 3, 5) else ""
        modifier = ""
        if self.group == "static":
            modifier = "static "
        elif self.group == "direct":
            modifier = ("", "public ", "final ", "public final ", "", "protected ")[i]
            if i in (2, 4):
                self.headers[self.leaf] = "final class Tile"
        self.add(self.leaf, f"{modifier}int place({params}) {{ {gate}return {_mark('expression', expr)}; }}")

    def render(self):
        entries, spans = {}, {}
        folder = "art/" if self.i % 3 != 0 else ""
        header = ("package art;\n\n" if folder else "") + "// 绘图 · offset\n"
        together = self.group in ("direct", "parallel", "static") and self.i in (0, 2, 3)
        for owner, members in self.members.items():
            file = folder + ("Canvas" if together else owner) + ".java"
            title = self.headers.get(owner, f"class {owner}")
            entries[file] = entries.get(file, header) + title + " {\n" + "\n".join(members) + "\n}\n"
        entries.update(self.other)
        sources = {file: _render(file, body, spans) for file, body in entries.items()}
        return sources, spans

    def labels(self, spans):
        rows, evidence = [], {}
        for edges, pair in self.rows:
            calls = [spans[site] for site, _, _ in edges]
            for site, target, actual in edges:
                if actual is None:
                    continue
                for suffix in ("_x", "_y"):
                    evidence[site + suffix] = dict(role="argument", **spans[site + suffix])
                for suffix in ("_a", "_b"):
                    evidence[target + suffix] = dict(role="formal", **spans[target + suffix])
            row = dict(calls=calls, mayReach=pair is not None)
            if pair is not None:
                x, y = pair
                z = x + (5 if y else 2) if self.group == "boolean" else x * (2 + self.i % 3) - y
                row["values"] = dict(first=x, second=y, expression=z)
            rows.append(row)
        _check(len({_digest(r["calls"]) for r in rows}) == len(rows), "duplicate call chain")
        _check(bool(rows) == (self.mode != "open"), "truth/mode disagreement")
        return rows, list(evidence.values())


def _inputs(index, variation):
    # Vary sign/order and keep integer arithmetic far inside Java int.
    return ((8 + index, 2 + index) if variation == 0 else (1 + index, 10 + index))


def _plain(sheet, pair):
    group, i = sheet.group, sheet.i
    forms = {
        "direct": ("new",) * 6,
        "parentheses": ("once", "twice", "deep", "split", "twice", "split"),
        "local": ("plain", "fixed", "wrap", "copy", "nested", "copies"),
        "boolean": ("new", "plain", "once", "fixed", "copy", "deep"),
        "static": ("static",) * 6,
    }
    pre, recv = _receiver("Tile", forms[group][i])
    x, y = pair
    a, b = str(x), str(y)
    owner = "Canvas"
    if group == "parentheses" and i >= 4:
        a, b = f"({a} + 1)", f"({b})"
        x += 1
    if group == "direct" and i == 5:
        pre += f"int width = {a}; "
        a = "width"
    if group == "boolean":
        b = ("true" if x > y else "false") if i < 3 else f"{x} > {y}"
        y = x > y
    if group == "static":
        if i in (0, 1):
            owner, recv = "Tile", ""
        if i in (1, 3, 5):
            a, b = f"{x} + 1", f"{y} * 2"
            x, y = x + 1, y * 2
        if i == 4:
            pre, a = f"int side = {x}; ", "side"
    body = pre + "return " + _call("root", recv, "place", a, b) + ";"
    sheet.entry(body, instance=i in (1, 3, 4), owner=owner)
    sheet.trace([("root", "target", (x, y))], (x, y))


def _parallel(sheet, pair):
    i = sheet.i
    x, y = pair
    pairs = [pair, pair if i in (0, 4) else (y, x)]
    if i in (2, 5):
        pairs.append((x + y, 1))
    roots = []
    for j, (a, b) in enumerate(pairs):
        key = f"root{j}"
        pre, recv = _receiver("Tile", ("new", "once", "fixed", "new", "plain", "twice")[i])
        call = _call(key, recv, "place", str(a), str(b))
        roots.append(call)
        if i not in (0, 3, 4):
            sheet.entry(pre + "return " + call + ";", name=f"view{j}", owner=f"Board{j}" if i == 2 else "Canvas")
        sheet.trace([(key, "target", (a, b))], (a, b))
    if i in (0, 3, 4):
        sheet.entry(pre + "return " + " + ".join(roots) + ";")


def _path(sheet, pair):
    group, i = sheet.group, sheet.i
    root_form = ("new", "static", "once", "plain", "fixed", "twice")[i]
    leaf_form = ("new", "once", "plain", "fixed", "new", "copy")[i]
    pre, recv = _receiver("Tile", leaf_form)
    a, b, gate = "u", "v", ""
    if group == "transport":
        a, b = (("v", "u"), ("u + 2", "v - 1"), ("v * 2", "u + v"),
                ("bump", "u"), ("v - u", "u * 3"), ("u + v", "wide"))[i]
        if i == 3:
            pre += "int bump = v + 3; "
        if i == 5:
            pre += "int wide = u * 2; "
    if group == "gates" and i in (1, 4, 5):
        gate = "if (u == v || u < v) return 1; " if i != 5 else "if (u > v) return 1; "
    inner = _call("inner", recv, "place", a, b)
    if group == "gates" and i == 2:
        inner = "u < v ? " + inner + " : 0"
    params = _params("route", "u", "v")
    modifier = "static " if root_form == "static" else ""
    sheet.add("Guide", f"{modifier}int route({params}) {{ {pre}{gate}return {inner}; }}")
    bridge = (group == "relay" and i >= 3) or (group == "transport" and i >= 4)
    if bridge:
        params = _params("middle", "left", "right")
        pre, recv = _receiver("Guide", root_form)
        next_call = _call("middle", recv, "route", "left", "right")
        sheet.add("Ribbon", f"int carry({params}) {{ {pre}return {next_call}; }}")
    x, y = pair
    for j, (u, v) in enumerate((pair, (y, x))):
        site = f"view{j}"
        pre, recv = _receiver("Ribbon", "new") if bridge else _receiver("Guide", root_form)
        call = _call(site, recv, "carry" if bridge else "route", str(u), str(v))
        if group == "gates" and i == 3:
            call = ("true" if j == 0 else "false") + " ? " + call + " : 0"
        sheet.entry(pre + "return " + call + ";", name=site, instance=bool(j))
        if group == "transport":
            result = ((v, u), (u + 2, v - 1), (v * 2, u + v), (v + 3, u),
                      (v - u, u * 3), (u + v, u * 2))[i]
        else:
            result = (u, v)
        arrives = reaches = True
        if group == "gates":
            arrives = not (i == 3 and j == 1)
            reaches = arrives and (True, u > v, u < v, True, u > v, u <= v)[i]
        selected = reaches and not (group == "gates" and i in (0, 3, 5) and u <= v)
        edges = [("inner", "target", result if reaches else None)]
        if bridge:
            edges.append(("middle", "route", (u, v)))
        edges.append((site, "middle" if bridge else "route", (u, v) if arrives else None))
        sheet.trace(edges, result if selected else None)


def _ownership(sheet, pair):
    """A distinct declaration with the same method name is not a second edge."""
    i = sheet.i
    x, y = map(str, pair)
    alternate = "class Tile { int place(int x, int y) { return y - x; } }\n"
    if i in (1, 4):
        sheet.other["poster/Tile.java"] = "package poster;\n" + alternate
        sheet.other["poster/Frame.java"] = ("package poster;\nclass Frame { int sketch() { "
                                           "return new Tile().place(70, 71); } }\n")
    else:
        sheet.add("Badge", "int place(int x, int y) { return y - x; }")
        if i in (2, 3, 5):
            sheet.entry("return new Badge().place(52, 53);", "caption")
    pre, recv = _receiver("Tile", ("new", "plain", "twice", "fixed", "new", "plain")[i])
    expr = _call("draw", recv, "place", x, y)
    if i == 5:
        # Two disjoint local scopes intentionally use the same simple name.
        pre = "{ Badge brush = new Badge(); brush.place(7, 6); } { " + pre
    sheet.entry(pre + "return " + expr + ";" + (" }" if i == 5 else ""))
    sheet.trace([("draw", "target", pair)], pair)


def _overload(sheet, pair):
    """The invoked overload is uniquely better for two int expressions."""
    i = sheet.i
    signature = ("int x", "int x, int y, int z", "long x, long y",
                 "boolean x, int y", "int x, long y", "long x, int y")[i]
    args = ("91", "91, 92, 93", "91L, 92L", "true, 92", "91, 92L", "91L, 92")[i]
    sheet.add("Tile", f"int place({signature}) {{ return 0; }}")
    sheet.entry(f"return new Tile().place({args});", "caption")
    pre, recv = _receiver("Tile", ("new", "plain", "new", "twice", "fixed", "once")[i])
    expr = _call("draw", recv, "place", *map(str, pair))
    sheet.entry(pre + "return " + expr + ";")
    sheet.trace([("draw", "target", pair)], pair)


def _uncertain(sheet, pair):
    """An open incoming edge cannot establish the full caller tuple."""
    i = sheet.i
    a, b = map(str, pair)
    if sheet.group == "other":
        # No resolved edge into Tile.place. Each would-be caller instead
        # selects a different declaration or a different overload.
        sheet.mode = "open"
        if i == 0:
            sheet.add("Tile", "int place(int a) { return a; }")
            call = f"new Tile().place({a})"
        elif i == 1:
            sheet.add("Tile", "int place(long a, long b) { return 1; }")
            call = f"new Tile().place({a}L, {b}L)"
        elif i == 2:
            sheet.add("Badge", "int place(int a, int b) { return a; }")
            call = f"new Badge().place({a}, {b})"
        elif i == 3:
            sheet.headers["Badge"] = "class Badge extends Tile"
            sheet.add("Badge", "int place(int a, int b) { return b; }")
            call = f"new Badge().place({a}, {b})"
        elif i == 4:
            call = "new Tile() { int place(int a, int b) { return 1; } }.place(" + a + ", " + b + ")"
        else:
            sheet.headers["Badge"] = "class Badge extends Tile"
            sheet.add("Badge", "int place(int a, int b) { return b; }")
            sheet.entry("Tile pen = new Tile(); pen = new Badge(); " + f"return pen.place({a}, {b});")
            return
        sheet.entry("return " + call + ";")
        return

    mixed = sheet.group == "mixed"
    sheet.mode = "mixed" if mixed else "open"
    if mixed:
        pre, recv = _receiver("Tile", ("once", "new", "plain", "fixed", "twice", "new")[i])
        sheet.entry(pre + "return " + _call("known", recv, "place", a, b) + ";")
        sheet.trace([("known", "target", pair)], pair)
    # At least one unbound integer, open target or missing supertype.
    if not mixed and i == 4:
        sheet.headers["Tile"] = "class Tile extends AbsentLayer"
        sheet.entry(f"return new Tile().place({a}, {b});")
        return
    if mixed:
        a, b = f"{a} + 2", f"{b} - 1"

    if i == 0:
        body = f"int preview(int n) {{ return new Tile().place(n, {b}); }}"
    elif i == 1:
        body = f"int preview(Tile t, int n) {{ return t.place({a}, n); }}"
    elif i == 2:
        sheet.headers["Badge"] = "class Badge extends Tile"
        sheet.add("Badge", "int place(int a, int b) { return a; }")
        body = f"int preview(Tile t, int n) {{ return t.place(n, {b}); }}"
    elif i == 3:
        body = f"int preview(int n) {{ Tile t = new Tile(); return t.place({a}, n); }}"
    elif i == 4:
        # An incomplete ancestor chain on the *possible* additional caller.
        sheet.headers["Badge"] = "class Badge extends AbsentLayer"
        sheet.add("Badge", "int trim() { return 0; }")
        body = f"int preview(int n) {{ return new Badge().place(n, {b}); }}"
    else:
        sheet.add("Tile", "int place(int a, long n) { return a; }")
        body = f"int preview(int n) {{ return new Tile().place({b}, n); }}"
    sheet.add("Canvas", body)


def _pressure(sheet, pair):
    i = sheet.i
    sheet.mode = "pressure"
    x, y = pair
    if i < 3:
        for j in range((33, 39, 51)[i]):
            key, actual = f"root{j}", (x + j, y)
            pre, recv = _receiver("Tile", ("new", "once", "plain")[i])
            sheet.entry(pre + "return " + _call(key, recv, "place", *map(str, actual)) + ";",
                        name=f"draw{j}", owner=f"Canvas{j // 10}")
            sheet.trace([(key, "target", actual)], actual)
        return
    # Each relay swaps the tuple exactly once. Count the swaps from the root.
    n = (6, 8, 11)[i - 3]
    edges = []
    for j in range(n):
        owner, key = f"Panel{j}", f"step{j}"
        target = f"Panel{j - 1}" if j else "Tile"
        name = f"mark{j - 1}" if j else "place"
        method = _params(key, "a", "b")
        call = _call(key, f"new {target}().", name, "b", "a")
        sheet.add(owner, f"int mark{j}({method}) {{ return {call}; }}")
        edges.append((key, f"step{j - 1}" if j else "target", pair[::-1] if (n - j) % 2 else pair))
    call = _call("root", f"new Panel{n - 1}().", f"mark{n - 1}", str(x), str(y))
    sheet.entry("return " + call + ";")
    edges.append(("root", f"step{n - 1}", pair))
    sheet.trace(edges, pair[::-1] if n % 2 else pair)


def _case(group, i, variation):
    sheet = _Sheet(group, i, variation)
    sheet.leaf_method()
    build = {"parallel": _parallel, "relay": _path, "transport": _path, "gates": _path,
             "ownership": _ownership, "overload": _overload, "open": _uncertain,
             "other": _uncertain, "mixed": _uncertain, "pressure": _pressure}.get(group, _plain)
    build(sheet, _inputs(i, variation))
    sources, spans = sheet.render()
    rows, evidence = sheet.labels(spans)
    for read in _READS:
        expected = []
        for row in rows:
            goal = dict(calls=row["calls"], mayReach=row["mayReach"])
            if row["mayReach"]:
                goal["value"] = row["values"][read]
            expected.append(goal)
        snap = _digest(sources)
        reference = dict(id=_digest([snap, read])[:20], snapshot=snap, family=_digest([group, i])[:16],
                         stratum=group, selection=read, variant=variation, **spans[read])
        yield (dict(**reference, sources=sources),
               dict(**reference, mode=sheet.mode, contexts=expected, evidence=evidence))


def _inventory():
    library = {}
    seen, ids = set(), set()
    for group in _STRATA:
        for i in range(6):
            cases = []
            for variation in range(2):
                triple = list(_case(group, i, variation))
                s = triple[0][0]["snapshot"]
                _check(s not in seen, "duplicate snapshot")
                seen.add(s)
                for q, y in triple:
                    _check(q["id"] not in ids, "duplicate request")
                    ids.add(q["id"])
                    _check(q["snapshot"] == s, "inconsistent snapshot")
                    for location in [q, *y["evidence"], *(c for r in y["contexts"] for c in r["calls"])]:
                        src = q["sources"][location["file"]].encode()
                        start, end = _bounds(location)
                        _check(0 <= start < end <= len(src) and b"\xc2\xab" not in src, "location outside source")
                        _check(src[:start].count(b"\n") + 1 == location["line"], "bad line")
                        src[start:end].decode()
                    cases.append((q, y))
            library[group, i] = cases
    return library


def _denominator(labels):
    def measure(items):
        return dict(requests=len(items), families=len({x["family"] for x in items}),
                    snapshots=len({x["snapshot"] for x in items}),
                    chains=sum(len(x["contexts"]) for x in items),
                    reached=sum(c["mayReach"] for x in items for c in x["contexts"]),
                    skipped=sum(not c["mayReach"] for x in items for c in x["contexts"]),
                    callOccurrences=sum(len(c["calls"]) for x in items for c in x["contexts"]))

    return dict(**measure(labels),
                byMode={k: measure([y for y in labels if y["mode"] == k])
                        for k in ("closed", "mixed", "open", "pressure")},
                selections=Counter(y["selection"] for y in labels),
                strata=Counter(y["stratum"] for y in labels))


def _register(library, seed):
    _check(type(seed) is str and re.fullmatch("[0-9a-f]{64}", seed), "invalid draw")
    result = {"development": [], "holdout": []}
    for group in _STRATA:
        # Pair related open/mixed forms and retain both pressure axes in each half.
        bucket = "open" if group == "mixed" else group
        order = sorted(range(6), key=lambda i: _digest([seed, bucket, i]))
        if group == "pressure" and len({i < 3 for i in order[:3]}) == 1:
            order[2], order[3] = order[3], order[2]
        for j, index in enumerate(order):
            result["development" if j < 3 else "holdout"].extend(library[group, index])
    families = [{q["family"] for q, _ in part} for part in result.values()]
    _check(not families[0] & families[1] and min(map(len, families)) == len(_STRATA) * 3, "split collision")
    return result


def freeze(folder, seed=None):
    library = _inventory()
    folder.mkdir(mode=0o700)
    questions, labels = zip(*(item for cases in library.values() for item in cases), strict=True)
    q = _write(folder / "all-questions.json", questions)
    y = _write(folder / "all-labels.json", dict(questions=q, labels=labels))
    manifest = dict(script=sha256(Path(__file__).read_bytes()).hexdigest(), questions=q, labels=y,
                    denominator=_denominator(labels), splits={})
    _write(folder / "protocol.json", manifest)
    seed = seed if seed is not None else secrets.token_hex(32)
    manifest["draw"] = _write(folder / "draw.json", dict(seed=seed))
    for name, group in _register(library, seed).items():
        home = folder / name
        home.mkdir(mode=0o700)
        items = sorted(group, key=lambda pair: pair[0]["id"])
        questions, labels = zip(*items, strict=True)
        q = _write(home / "questions.json", questions)
        y = _write(home / "labels.json", dict(questions=q, labels=labels))
        manifest["splits"][name] = dict(questions=q, labels=y, denominator=_denominator(labels))
    _write(folder / "manifest.json", manifest)
    return manifest


def _engine():
    import jstring
    root = Path(jstring.__file__).resolve().parent
    h = sha256()
    for path in sorted(root.rglob("*.py"), key=lambda p: p.relative_to(root).as_posix()):
        source = path.read_text(encoding="utf-8").encode()
        h.update(_encode([path.relative_to(root).as_posix(), sha256(source).hexdigest()]))
    return h.hexdigest()


def run(questions, facts, reverse=False):
    """Consume only the question side. Every observation passes the public endpoint."""
    from jstring import Inspector

    _check(facts in _FACTS, "query name")
    begin = perf_counter_ns()
    engine = _engine()
    grouped = defaultdict(list)
    for q in questions:
        _check(_digest(q["sources"]) == q["snapshot"], "snapshot mismatch")
        grouped[q["snapshot"]].append(q)
    times, rows = [0, 0], []
    for snap in sorted(grouped, reverse=reverse):
        batch = sorted(grouped[snap], key=lambda x: x["id"], reverse=reverse)
        sources = batch[0]["sources"]
        if reverse:
            sources = dict(reversed(list(sources.items())))
        view = None
        for q in batch:
            row = dict(id=q["id"])
            for i, key in enumerate(("first", "repeat")):
                try:
                    if view is None:
                        view = Inspector(sources)
                    start = perf_counter_ns()
                    result = view.at(q["file"], **q["byteOffset"], facts=facts)
                    times[i] += perf_counter_ns() - start
                    row[key] = json.loads(_encode(result))
                except Exception as error:
                    row[key] = {"error": type(error).__name__}
            rows.append(row)
    _check(_engine() == engine, "changed engine")
    result = dict(engine=engine, questions=_digest(questions), facts=facts,
                  rows=sorted(rows, key=lambda row: row["id"]))
    timing = dict(firstNs=times[0], repeatNs=times[1], snapshots=len(grouped), wallNs=perf_counter_ns()-begin)
    return result, timing


def _bounds(item):
    span = item["byteOffset"]
    start, end = span["start"], span["end"]
    _check(type(start) is type(end) is int and 0 <= start < end, "byte range")
    return start, end


def _location(item, default=None):
    file, line = item.get("file", default), item["line"]
    _check(isinstance(file, str) and file and type(line) is int and line >= 1, "location")
    return (file, line, *_bounds(item))


def _chain(row):
    calls = row["calls"]
    _check(isinstance(calls, list) and calls, "call string")
    return tuple(_location(site) for site in calls)


def _status(item):
    flag, reasons = item["complete"], item["reasons"]
    _check(type(flag) is bool and isinstance(reasons, list)
           and all(isinstance(reason, str) and reason.strip() for reason in reasons)
           and bool(reasons) != flag, "completion")
    return flag


def _same(row, reference):
    if row["mayReach"] is not reference["mayReach"]:
        return False
    if not reference["mayReach"]:
        return "value" not in row
    return (type(row.get("value")) is type(reference["value"])
            and row["value"] == reference["value"])


def _support(label, fact):
    def anchors(items):
        return {(item["role"], _location(item)) for item in items if item["role"] in {"formal", "argument"}}
    expected = anchors(label["evidence"])
    try:
        observed = anchors(fact["evidence"])
    except (TypeError, KeyError, ValueError, AttributeError):
        return dict(expected=len(expected), matched=0, extra=0, malformed=1)
    return dict(expected=len(expected), matched=len(observed & expected),
                extra=len(observed - expected), malformed=0)


def _evaluate(label, result, name):
    if "error" in result:
        return dict(status="exception")
    fact = result["facts"][name]
    selection = _location(label)
    if _location(result) != selection or _location(fact, label["file"]) != selection:
        return dict(status="position")
    closed = _status(fact)
    expected = {_chain(x): x for x in label["contexts"]}
    hit, wrong, extra, seen = set(), set(), set(), set()
    incomplete = duplicates = 0
    _check(isinstance(fact["contexts"], list), "contexts")
    for row in fact["contexts"]:
        chain = _chain(row)
        if chain in seen:
            duplicates += 1
        seen.add(chain)
        if not _status(row):
            _check(row["mayReach"] is None and "value" not in row, "open row has answer")
            incomplete += 1
        elif chain not in expected:
            extra.add(chain)
        elif _same(row, expected[chain]):
            hit.add(chain)
        else:
            wrong.add(chain)
    budget = any(re.search(r"limit|budget|exceed", reason, re.I) for reason in fact["reasons"])
    mode = label["mode"]
    if duplicates:
        status = "duplicate"
    elif extra:
        status = "spurious"
    elif wrong:
        status = "wrong"
    elif closed and (mode in {"open", "mixed"} or incomplete):
        status = "overclaim"
    elif closed:
        status = "exact" if len(hit) == len(expected) else "lost"
    elif mode == "open":
        status = "deferred"
    elif mode == "mixed" and len(hit) == len(expected):
        status = "known-subset"
    elif mode == "pressure" and budget:
        status = "capped"
    elif hit:
        status = "partial"
    else:
        status = "unknown"
    return dict(status=status, budget=budget,
                chains=dict(matched=len(hit), missing=len(expected.keys() - hit - wrong), wrong=len(wrong),
                            spurious=len(extra), duplicate=duplicates, incomplete=incomplete),
                support=_support(label, fact))


def score(reference, observed):
    _check(reference["questions"] == observed["questions"], "question fingerprint")
    name = observed["facts"]
    _check(name in _FACTS, "unknown fact")
    labels, rows = reference["labels"], observed["rows"]
    _check([x["id"] for x in labels] == [x["id"] for x in rows], "missing, duplicate, or reordered observations")
    totals = Counter()
    strata, modes, reads, chains, support = (defaultdict(Counter) for _ in range(5))
    results = []
    unstable = 0
    for y, row in zip(labels, rows, strict=True):
        try:
            detail = _evaluate(y, row["first"], name)
        except (KeyError, AttributeError, TypeError, ValueError):
            detail = dict(status="schema")
        stable = _encode(row.get("first")) == _encode(row.get("repeat"))
        unstable += int(not stable)
        status, mode = detail["status"], y["mode"]
        totals[status] += 1
        strata[y["stratum"]][status] += 1
        modes[mode][status] += 1
        reads[y["selection"]][status] += 1
        chains[mode].update(detail.get("chains", {"missing": len(y["contexts"])}))
        support[mode].update(detail.get("support", {"expected": len(y["evidence"]), "malformed": 1}))
        results.append(dict(id=y["id"], family=y["family"], stratum=y["stratum"], mode=mode,
                            selection=y["selection"], stable=stable, **detail))
    return dict(engine=observed["engine"], questions=observed["questions"], facts=name,
                denominator=_denominator(labels), totals=totals, strata=strata, modes=modes, reads=reads,
                chains=chains, support=support, unstable=unstable, rows=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="stage", required=True)
    setup = commands.add_parser("freeze")
    setup.add_argument("--root", required=True, type=Path)
    setup.add_argument("--draw", type=Path, help="Replay the original draw")
    request = commands.add_parser("run")
    request.add_argument("--questions", required=True, type=Path)
    request.add_argument("--facts", choices=_FACTS, required=True)
    request.add_argument("--reverse", action="store_true")
    request.add_argument("--out", required=True, type=Path)
    judge = commands.add_parser("score")
    judge.add_argument("--labels", required=True, type=Path)
    judge.add_argument("--responses", required=True, type=Path)
    judge.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if args.stage == "freeze":
        seed = _read(args.draw)["seed"] if args.draw else None
        summary = freeze(args.root, seed)
    elif args.stage == "run":
        observed, timing = run(_read(args.questions), args.facts, args.reverse)
        summary = dict(responses=_write(args.out, observed), questions=observed["questions"], facts=args.facts,
                       engine=observed["engine"], reverse=args.reverse, **timing)
    else:
        report = score(_read(args.labels), _read(args.responses))
        summary = {key: value for key, value in report.items() if key not in {"rows", "denominator"}}
        summary["score"] = _write(args.out, report)
    print(json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    main()
