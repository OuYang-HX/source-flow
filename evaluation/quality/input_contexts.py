"""Pinned synthetic Java call-chain exercises. No Java compilation or execution."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from time import perf_counter_ns

from .public_python_bindings import engine_digest


FACT = "input_contexts"
BASELINE = "de993b1ec5f046837862b3aa646e25d1dedf6e8df427a013103db44d2aaeb55a"
FROZEN = "8064308b0bbc257316965e0b5dd0d8528e4f2ada91fc9ba1b5ad4721c692863e"
OPEN = "unknown"
SKIP = "excluded"
_TAG = re.compile(r"«([0-4x])([^«»]*)»")


def _digest(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _exercise(family, source, rows, *, order=None):
    """Spans are determined solely by markers in the original teaching text."""
    files = source if type(source) is dict else {"Paper.java": "class Paper {\n" + source + "\n}\n"}
    sources, markers = {}, {}
    for file, text in files.items():
        base, cursor = "", 0
        for tag in _TAG.finditer(text):
            base += text[cursor:tag.start()]
            lo = len(base.encode())
            base += tag[2]
            if tag[1] in markers:
                raise ValueError("reused source mark")
            markers[tag[1]] = dict(file=file, start=lo, end=len(base.encode()))
            cursor = tag.end()
        sources[file] = base + text[cursor:]
        if any(mark in sources[file] for mark in "«»"):
            raise ValueError("unclosed source mark")
    selection = markers.pop("x")
    calls = [markers[k] for k in (sorted(markers) if order is None else order)]
    entries, labels = [], []
    for inputs, trace, outcome in rows:
        entries.append(list(inputs))
        if outcome == OPEN:
            if trace:
                raise ValueError("unknown with an asserted trace")
            labels.append(dict(state=OPEN))
        else:
            if outcome != SKIP and len(trace) != len(calls):
                raise ValueError("incomplete expected call trace")
            state = SKIP if outcome == SKIP else "exact"
            value = None if outcome == SKIP else outcome
            labels.append(dict(state=state, arguments=[list(a) for a in trace], value=value))
    return dict(family=family, sources=sources, selection=selection,
                contract=dict(calls=calls, inputs=entries), labels=labels)


def _cases():
    yield _exercise("paired-axes", {
        "Board.java": "package ink;\nclass Board {\n// 画布\n"
                      "static int paint(int w, int h) { return «0Metrics.area(w, h)»; }\n"
                      "static int elsewhere() { return Metrics.area(10, 8); }\n}",
        "Metrics.java": "package ink;\nclass Metrics { static int area(int a,int b) { return «xa * b»; } }",
    }, [((w, h), [(w, h)], w*h) for w, h in [(2, 5), (5, 2), (-2, 0), (2, 5), (0, 3)]])

    yield _exercise("copies-and-swaps", {
        "Sheet.java": "package ink; class Sheet { static int size(int w, int h) {"
                      " int x = w + 1; int y = h; return «0Frame.fit(y, x)»; } }",
        "Frame.java": "package ink; class Frame { static int fit(int v, int u) {"
                      " int edge = v; edge = edge - 2; return «1Grid.gap(u, edge)»; } }",
        "Grid.java": "package ink; class Grid { static int gap(int a, int b) {"
                     " int n = a - b; return «xn»; } }",
    }, [((w, h), [(h, w+1), (w+1, h-2)], w-h+3) for w in (-4, 0, 7) for h in (-3, 2, 9)])

    yield _exercise("open-entry",
                    "public static int draw(int extra) { return «0width(8)»; }\n"
                    "static int width(int n) { return «xn + 1»; }", [((None,), [(8,)], 9)])

    yield _exercise("open-forward",
                    "static int fit(int x, int y) { return «0place(x, y)»; }\n"
                    "static int place(int a, int b) { return «xa» - b; }",
                    [((4, None), [(4, None)], 4), ((None, 2), [], OPEN), ((5, 4), [(5, 4)], 5)])

    yield _exercise("selected-only",
                    "static int draw() { return area(2) + «0area(9)»; }\n"
                    "static int area(int x) { return «xx» + 6; }", [((), [(9,)], 9)])

    yield _exercise("guarded-call",
                    "static int fit(int width) { if (width < 0) return 0; return «0nudge(width)»; }\n"
                    "static int nudge(int k) { return «xk + 2»; }",
                    [((-2,), [], SKIP), ((0,), [(0,)], 2), ((7,), [(7,)], 9), ((None,), [], OPEN)])

    yield _exercise("callee-return",
                    "static int paint(boolean flag, int h) { return «0line(h, flag)»; }\n"
                    "static int line(int n, boolean show) { if (!show) return 0; return «xn * 2»; }",
                    [((False, None), [(None, False)], SKIP), ((True, 9), [(9, True)], 18),
                     ((True, None), [], OPEN), ((None, 8), [], OPEN)])

    yield _exercise("middle-return",
                    "static int run(int k) { return «0choose(k)»; }\n"
                    "static int choose(int s) { if (s == 0) return 1; return «1glyph(s - 1)»; }\n"
                    "static int glyph(int v) { return «xv»; }",
                    [((0,), [(0,)], SKIP), ((-1,), [(-1,), (-2,)], -2), ((3,), [(3,), (2,)], 2)])

    yield _exercise("boolean-branch",
                    "static boolean draw(boolean on, int h) { return on && «0fits(h)»; }\n"
                    "static boolean fits(int n) { return «xn >= 0»; }",
                    [((False, -1), [], SKIP), ((True, 0), [(0,)], True), ((True, -1), [(-1,)], False),
                     ((None, 2), [], OPEN)])

    yield _exercise("short-selection",
                    "static boolean mark(int y) { return «0inRow(y)»; }\n"
                    "static boolean inRow(int n) { return n == 0 || «x12 / n» > 2; }",
                    [((0,), [(0,)], SKIP), ((-5,), [(-5,)], -2), ((3,), [(3,)], 4)])

    yield _exercise("conditional-arm",
                    "static int draw(boolean flag, int k) { return flag ? «0edge(k)» : 0; }\n"
                    "static int edge(int z) { return «xz»; }",
                    [((True, 8), [(8,)], 8), ((False, 8), [], SKIP), ((None, 3), [], OPEN)])

    yield _exercise("joint-guard",
                    "static int pad(int x, boolean tall) { int h = x; if (tall) h = h + 2;"
                    " else h = h - 2; return «0space(h, tall)»; }\n"
                    "static int space(int h, boolean tall) { if (tall) return 0; return «xh + 1»; }",
                    [((v, b), [(v+2 if b else v-2, b)], SKIP if b else v-1)
                     for b in (False, True) for v in (-1, 0, 4)])

    yield _exercise("prefix-order",
                    "static int paint(int d) { return 24/d + «0width(3)»; }\n"
                    "static int width(int w) { return «xw»; }",
                    [((0,), [], OPEN), ((2,), [(3,)], 3), ((None,), [], OPEN)])
    yield _exercise("suffix-order",
                    "static int paint(int d) { return «0width(3)» + 24/d; }\n"
                    "static int width(int w) { return «xw»; }",
                    [((0,), [(3,)], 3), ((None,), [(3,)], 3)])

    yield _exercise("all-actuals",
                    "static int run(int d) { return «0grid(5, 9 % d)»; }\n"
                    "static int grid(int a, int b) { return «xa»; }",
                    [((0,), [], OPEN), ((4,), [(5, 1)], 5), ((None,), [], OPEN)])
    yield _exercise("prefix-helper",
                    "static int sample() { return 7 / blank() + «0edge(1)»; }\n"
                    "static int blank() { return 0; }\n"
                    "static int edge(int size) { return «xsize»; }", [((), [], OPEN)])
    yield _exercise("leaf-division",
                    "static int draw(int a) { return «0amount(a)»; }\n"
                    "static int amount(int d) { return «x-13 / d»; }",
                    [((0,), [], OPEN), ((-3,), [(-3,)], 4), ((4,), [(4,)], -3)])
    yield _exercise("helpers",
                    "static int layout(int a) { return «0offset(doubleIt(a), a)»; }\n"
                    "static int doubleIt(int x) { return x * 2; }\n"
                    "static int offset(int n, int m) { return «xdoubleIt(n - m)»; }",
                    [((k,), [(2*k, k)], 2*k) for k in (-4, 0, 7)])

    yield _exercise("static-overload",
                    "static int render(byte w) { return «0side(w)»; }\n"
                    "static int side(long n) { return 0; }\n"
                    "static int side(int w) { return «xw + 3»; }",
                    [((k,), [(k,)], k+3) for k in (-128, 0, 127)])
    yield _exercise("narrowing-and-wrap",
                    "static int draw(int tone) { return «0ink((byte)tone)»; }\n"
                    "static int ink(byte shade) { return «xshade + 128»; }",
                    [((v,), [(v - 256*((v+128)//256),)], (v + 128) % 256)
                     for v in (-257, -129, -128, -1, 0, 127, 128, 255, 256)])
    yield _exercise("wrapping-int",
                    "static int layout(int n) { return «0add(n)»; }\n"
                    "static int add(int p) { return «xp + 1»; }",
                    [((2147483647,), [(2147483647,)], -2147483648), ((-2,), [(-2,)], -1)])
    yield _exercise("signed-shifts",
                    "static int outline(int hue, int shift) { return «0mix(hue, shift)»; }\n"
                    "static int mix(int h, int n) { return «x(h >>> n) & 15»; }",
                    [((v, n), [(v, n)], ((v % 2**32)//(2**(n % 32))) % 16)
                     for v in (-1, -8, 16) for n in (-1, 1, 32)])
    yield _exercise("long-bound",
                    "static long draw(long n) { return «0pad(n)»; }\n"
                    "static long pad(long n) { return «xn + 1L»; }",
                    [((2**53-2,), [(2**53-2,)], 2**53-1), ((2**53-1,), [], OPEN)])
    yield _exercise("char-bound",
                    "static int draw(char c) { return «0offset(c)»; }\n"
                    "static int offset(int n) { return «xn - 1»; }",
                    [((0,), [(0,)], -1), ((65535,), [(65535,)], 65534)])
    yield _exercise("constant-field",
                    "static final int GAP = 4;\nstatic int stages() { return «0add(GAP)»; }\n"
                    "static int add(int x) { return «xx + 1»; }", [((), [(4,)], 5)])
    yield _exercise("fresh-local-record", {
        "Tile.java": "class Tile { int x; }",
        "Paint.java": "class Paint { static int line(int w) { Tile a = new Tile(); Tile b = a;"
                      " a.x = 3; b.x = w; return «0edge(a.x)»; }\n"
                      "static int edge(int n) { return «xn»; } }",
    }, [((v,), [(v,)], v) for v in (-3, 0, 7)])
    yield _exercise("single-entry",
                    "static int run() { return «0edge(6)»; }\n"
                    "static int edge(int n) { return «xn * n»; }", [((), [(6,)], 36)])

    # A caller may lack an entry, a complete target, or a provably normal prefix.
    common = "static int edge(int n) { return «xn»; }"
    root = "static int run() { return «0edge(4)»; }\n"
    cases = (
        ("virtual-method", "int run() { return «0edge(4)»; }\nint edge(int n) { return «xn»; }"),
        ("new-instance", "static int run() { return «0new Paper().edge(4)»; }\n"
                         "int edge(int n) { return «xn»; }"),
        ("dynamic-source", "static int run() { return «0edge(Other.value())»; }\n" + common),
        ("missing-target", "static int run() { return «0Other.edge(4)»; }\n" + common),
        ("overload-disconnect", root + "static int edge(int n) { return n; }\n"
                                       "static int edge(long n) { return «x1 + (int)n»; }"),
        ("irrelevant-target", root + "static int edge(int n) { return n; }\n"
                                     "static int width(int n) { return «xn»; }"),
        ("skipped-link", root + "static int edge(int n) { return width(n); }\n"
                                "static int width(int n) { return «xn»; }"),
        ("recursive", "static int run(int w) { if (w > 0) return «0run(w - 1)»; return «xw»; }"),
        ("recursive-argument", "static int run() { return «0edge(single())»; }\n"
                               "static int single() { return single(); }\n" + common),
        ("unknown-prefix", "static int run() { int n = Outside.size(); return «0edge(4)»; }\n" + common),
        ("mutable-static", "static int spare = 3; static int run() { return «0edge(spare)»; }\n" + common),
        ("loop", "static int run() { for(int i=0;i<2;i++) { int n = «0edge(i)»; } return 0; }\n" + common),
        ("exception", "static int run() { try { return «0edge(4)»; } finally { int i = 0; } }\n" + common),
        ("early-update", "static int run() { int i = 2; return «0edge(i++)»; }\n" + common),
        ("boxed", "static int run() { return «0edge(3)»; }\nstatic int edge(Integer n) { return «xn»; }"),
        ("reference-entry", "static int run(Paper p) { return «0edge(p.x)»; }\nint x;\n" + common),
        ("array-argument", "static int run() { int[] xs={3}; return «0edge(xs[0])»; }\n" + common),
        ("wrong-selection", root + "static int edge(int n) { int «xw» = n + 1; return w; }"),
        ("partial-call", "static int run() { return «0edge»(4); }\n" + common),
        ("constructor", {"Tile.java": "class Tile { int x; Tile() { x = 4; } }",
                         "Sheet.java": "class Sheet { static int handle() { Tile a = new Tile();"
                                       " return «0edge(a.x)»; }\n" + common + " }"}),
        ("alias-escape", {"Tile.java": "class Tile { int x; }",
                          "Sheet.java": "class Sheet { static int handle() { Tile a = new Tile();"
                                        " a.x = 2; Outside.accept(a); return «0edge(a.x)»; }\n" + common + " }"}),
        ("duplicate-owner", {"A.java": "class Paper { " + root + common + " }",
                             "B.java": "class Paper { static int edge(int n) { return n; } }"}),
    )
    for family, source in cases:
        values = {"recursive": (1,), "reference-entry": (None,)}.get(family, ())
        yield _exercise(family, source, [(values, [], OPEN)])
    for family, params, values in (("arity", "int p", ()), ("boolean-integer", "int p", (True,)),
                                   ("integer-boolean", "boolean p", (0,)), ("char-over", "char p", (-1,)),
                                   ("short-over", "short p", (32768,))):
        yield _exercise(family, f"static int run({params}) {{ return «0edge(3)»; }}\n" + common,
                        [(values, [], OPEN)])
    body = ("static int run() { return «0start(3)»; }\n"
            "static int start(int i) { return «1edge(i)»; }\n" + common)
    yield _exercise("permuted-links", body, [((), [], OPEN)], order="10")
    yield _exercise("duplicate-links", body, [((), [], OPEN)], order="001")
    chain = ("static int run() { return «0a(1)»; }\n"
             "static int a(int i) { return «1b(i+1)»; }\n"
             "static int b(int i) { return «2c(i+1)»; }\n"
             "static int c(int i) { return «3edge(i+1)»; }\n" + common)
    yield _exercise("max-depth", chain, [((), [(1,), (2,), (3,), (4,)], 4)])
    yield _exercise("max-inputs", "static int run(int v) { return «0edge(v)»; }\n" + common,
                    [((i,), [(i,)], i) for i in range(-16, 16)])


def inventory():
    rows = list(_cases())
    digest = _digest(rows)
    if digest != FROZEN:
        raise ValueError("the exercise inventory changed")
    labels = Counter(t["state"] for row in rows for t in row["labels"])
    return dict(digest=digest, cases=len(rows), labels=dict(labels), rows=rows)


def _at(where):
    return dict(file=where["file"], byteOffset={k: where[k] for k in ("start", "end")})


def _ask(view, row, mode):
    selected, contract = row["selection"], row["contract"]
    file = selected["file"]
    coords = (file, selected["start"], selected["end"])
    if mode == "baseline":
        return view.at(*coords, facts="contexts,allocation_contexts,integer_state")["facts"]
    if mode == "public":
        result = view.assess(*coords, fact=FACT, contract=contract)
        if any(result.get(k) != v for k, v in _at(selected).items()):
            return None
        return result["facts"][FACT]
    from jstring.input_contexts import InputContextContract, describe
    from jstring.structure import enclosing
    node = view.evaluator.exact_node(*coords)
    if not node:
        return None
    calls = tuple((c["file"], view.evaluator.exact_node(**c)) for c in contract["calls"])
    inputs = tuple(map(tuple, contract["inputs"]))
    request = InputContextContract(file, node, calls, inputs)
    return describe(view._ensure_flow(), file, node, view._unit(enclosing(node), "java"), contract=request)


def _grade(row, fact):
    """No credit for absent rows, false closure or unspecified proof scope."""
    expected, contract = row["labels"], row["contract"]
    def all_as(mark):
        return [mark] * len(expected)
    if not isinstance(fact, dict):
        return all_as("missing")
    if not (fact.get("kind") == "input-contexts" and fact.get("scope") == "selected-call-chain"
            and fact.get("allCallersCovered", False) is None and fact.get("complete") is fact.get("selectedComplete")
            and type(fact.get("complete")) is bool and fact.get("byteOffset") == _at(row["selection"])["byteOffset"]
            and type(fact.get("reasons")) is list and bool(fact["reasons"]) != fact["complete"]):
        return all_as("scope")
    contexts = fact.get("contexts")
    if not fact["complete"] and not contexts:
        return ["withheld" if t["state"] == OPEN else "missed" for t in expected]
    if (type(contexts) is not list or len(contexts) != len(expected)
            or fact["complete"] != all(t.get("complete") is True for t in contexts)):
        return all_as("count")
    calls = fact.get("calls", [])
    if (not fact.get("assumptions") or not fact.get("limitations") or len(calls) != len(contract["calls"])
            or any(any(item.get(k) != v for k, v in _at(ref).items()) or
                   not all(item.get(k, {}).get("byteOffset") for k in ("caller", "callee"))
                   for item, ref in zip(calls, contract["calls"]))):
        return all_as("evidence")
    grades = []
    for i, (response, label) in enumerate(zip(contexts, expected)):
        goal = label["state"]
        if (response.get("index") != i or type(response.get("complete")) is not bool or
                type(response.get("reasons")) is not list or bool(response["reasons"]) == response["complete"]):
            grades.append("shape")
        elif not response["complete"]:
            leak = response.get("mayReach") is not None or response.get("value") is not None
            grades.append("overclaim" if leak else "withheld" if goal == OPEN else "missed")
        elif goal == OPEN:
            grades.append("overclaim")
        elif response.get("mayReach") is not (goal == "exact"):
            grades.append("reach")
        elif _digest(response.get("value")) != _digest(label["value"]):
            grades.append("value")
        elif _digest(response.get("arguments")) != _digest(label["arguments"]):
            grades.append("arguments")
        else:
            grades.append(goal)
    return grades


def _baseline(row, facts):
    """Compare visible conditional rows only; old facts accept no input contract."""
    path = [_at(loc) for loc in reversed(row["contract"]["calls"])]
    result = {}
    for name in ("contexts", "allocation_contexts"):
        observed = []
        for old in facts[name].get("contexts", ()):
            if [{k: call[k] for k in ("file", "byteOffset")} for call in old["calls"]] == path:
                observed.append(old)
        if not observed:
            mark = "absent"
        elif len(observed) != 1 or not observed[0]["complete"]:
            mark = "unresolved"
        elif row["contract"]["inputs"] != [[]]:
            mark = "different-domain"
        else:
            goal, seen = row["labels"][0], observed[0]
            if goal["state"] == OPEN:
                mark = "outside-contract"
            elif (seen.get("mayReach") is (goal["state"] == "exact")
                  and _digest(seen.get("value")) == _digest(goal["value"])):
                mark = "matching-point"
            else:
                mark = "different-point"
        result[name] = mark
    result["integer_state"] = "complete" if facts["integer_state"]["complete"] else "unresolved"
    return result


def run(rows, mode, reverse=False):
    import jstring
    directory = Path(jstring.__file__).parent
    engine = engine_digest(directory)
    if mode == "baseline" and engine != BASELINE:
        raise ValueError("the original engine is required for baseline measurement")
    results, timings, repeats, counts = {}, {}, {}, Counter()
    for i in (reversed(range(len(rows))) if reverse else range(len(rows))):
        row = rows[i]
        first = before = None
        start = perf_counter_ns()
        try:
            view = jstring.Inspector(row["sources"])
            first = _ask(view, row, mode)
            timings[i] = perf_counter_ns() - start
            before = _digest(first)
            start = perf_counter_ns()
            again = _ask(view, row, mode)
            repeats[i] = perf_counter_ns() - start
            if before != _digest(again) or before != _digest(first):
                raise ValueError("unstable query")
            grades = _baseline(row, first) if mode == "baseline" else _grade(row, first)
        except Exception as exc:
            mark = "error-" + type(exc).__name__
            grades = ({"error": mark} if mode == "baseline" else [mark] * len(row["labels"]))
        counts.update((k+"-"+v for k, v in grades.items()) if mode == "baseline" else grades)
        results[i] = dict(index=i, family=row["family"], grades=grades, answer=first)
    if engine_digest(directory) != engine:
        raise ValueError("engine changed during measurement")
    ordered = [results[i] for i in range(len(rows))]
    def stats(ns):
        values = sorted(ns.values())
        n = len(values)
        if not n:
            return dict(measured=0)
        return dict(measured=n, total=sum(values), p50=values[(n-1)//2], p95=values[(95*n-1)//100])
    return dict(engine=engine, inventory=FROZEN, mode=mode, reverse=reverse, digest=_digest(ordered),
                coldNs=stats(timings), repeatNs=stats(repeats), counts=dict(counts), answers=ordered)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "baseline", "module", "public"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    data = inventory()
    if args.mode != "freeze":
        data = run(data["rows"], args.mode, args.reverse)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, sort_keys=True, indent=2)
    print(json.dumps({k: v for k, v in data.items() if k not in {"rows", "answers"}}, sort_keys=True))


if __name__ == "__main__":
    main()
