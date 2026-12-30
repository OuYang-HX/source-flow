"""Source-only, cross-file Java copy origins. The examples are never executed."""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from pathlib import Path
from time import perf_counter_ns
import argparse
import json
import re

from .public_python_bindings import engine_digest
from .public_sql_lint import _digest, _save


BASELINE = "d1fea9f2ec0d03d371e4334e47861efd8749de62875949b70eeee5071775451c"
FROZEN = "536f96d5865ccf51a099e356172b8754c992fe330c50a9a5fe21e0762ac3b650"
FILE = "paint/Canvas.java"
OLD = ("value", "state", "interproc", "argument_origins")
NEW = "return_origins"


def _point(file, source, span):
    return dict(file=file, line=source.encode().count(b"\n", 0, span[0]) + 1,
                byteOffset=dict(start=span[0], end=span[1]))


def _mark(file, text, marks):
    output, cursor = "", 0
    for match in re.finditer(r"«(\w+)\|([^»]+)»|§", text):
        output += text[cursor:match.start()]
        key, token = match.groups()
        if key:
            a = len(output.encode())
            output += token
            if key in marks:
                raise ValueError("duplicate marker")
            marks[key] = _point(file, output, [a, len(output.encode())])
        else:
            marks.setdefault("span", []).append(len(output.encode()))
        cursor = match.end()
    return output + text[cursor:]


def _case(key, group, files, expected, links):
    locations = {}
    sources = {file: _mark(file, source, locations) for file, source in files.items()}
    span = locations.pop("span")
    if len(span) != 2 or span[0] >= span[1] or any("«" in s or "»" in s for s in sources.values()):
        raise ValueError("invalid markers")
    roots = []
    for name in expected.split():
        roots.append(dict(locations[name], kind="literal" if name.startswith("lit") else "parameter"))
    # Each edge specifies the call name token, target declaration name,
    # and formal indices explicitly expected to participate in the result.
    edges = []
    for edge in links.split():
        source, target, indices = edge.split("/")
        edges.append(dict(name=locations[source], target=locations[target],
                          indices=[] if indices == "-" else [int(k) for k in indices.split(",")]))
    return dict(key=key, group=group, sources=sources, span=span, selection=_point(FILE, sources[FILE], span),
                origins=roots, links=edges)


def _sources(body, helper, *, extra="", result="int", arguments=None, noise="", helper_header="class Brush"):
    params = arguments if arguments is not None else "int «x|west», int «y|east», boolean «g|wide»"
    files = {FILE: "// 画布\npackage paint;\nclass Canvas {\n"
             f"    static {result} layout({params}) {{\n        {body}\n    }}\n}}\n"}
    if helper:
        files["paint/Brush.java"] = f"package paint;\n{helper_header} {{\n    {helper}\n}}\n"
    if extra:
        files["paint/Guide.java"] = "package paint;\nclass Guide {\n    " + extra + "\n}\n"
    if noise:
        files["paint/Swatch.java"] = "package paint;\nclass Swatch {\n    " + noise + "\n}\n"
    return files


def _method(body):
    return "static int «t|pair»(int left, int right) { " + body + " }"


def cases():
    rows = []

    def put(key, body, helper, expected="", links="", **kw):
        rows.append(_case(key, group, _sources(body, helper, **kw), expected, links))

    pair = "Brush.«s|pair»(west, east)"
    call = "return §" + pair + "§;"
    local = "int side = " + pair + ";\n        return §side§;"
    first, last = _method("return left;"), _method("return right;")
    group = "direct"
    put("first", call, first, "x", "s/t/0")
    put("second", call, last, "y", "s/t/1")
    put("swapped", "return §Brush.«s|pair»(east, west)§;", first, "y", "s/t/0")
    put("copied-back", local, first, "x", "s/t/0")
    put("overwritten", local, _method("int n = left; n = right; return n;"), "y", "s/t/1")
    put("rebind-formal", local, _method("left = right; return left;"), "y", "s/t/1")
    put("outer-copy", "int side = " + pair + "; int length = side; return §length§;", last, "y", "s/t/1")
    put("outer-overwrite", "int line = west; line = " + pair + "; return §line§;", last, "y", "s/t/1")
    put("parentheses", "return §(Brush.«s|pair»((west), east))§;", _method("return (left);"), "x", "s/t/0")
    put("bool", "return §Brush.«s|enabled»(wide)§;",
        "static boolean «t|enabled»(boolean show) { boolean v = show; return v; }",
        "g", "s/t/0", result="boolean")
    put("long-copy", "return §Brush.«s|width»(v)§;", "static long «t|width»(long value){ return value; }",
        "x", "s/t/0", result="long", arguments="long «x|v»")
    put("distinct-class", call, first, "x", "s/t/0",
        noise="static int pair(int left, int right) { return right; }")

    group = "nested"
    guide = "static int «u|pick»(int a, int b) { int step = a; return step; }"
    put("three-files", local, _method("int n = Guide.«q|pick»(right, left); return n;"),
        "y", "s/t/1 q/u/0", extra=guide)
    put("nested-argument", "return §Brush.«s|pair»(Guide.«q|pick»(east,west), west)§;",
        first, "y", "s/t/0 q/u/0", extra=guide)
    put("two-instances", "int a = Brush.«p|pair»(west,east); int b = Brush.«s|pair»(east,west); "
        "return §b§;", first, "y", "s/t/0")
    put("consumer-read", "int a = " + pair + "; return Guide.pick(§a§, east);", first, "x", "s/t/0", extra=guide)
    put("standalone-local", "int n = east; return §n§;", first, "y")
    put("overloaded", call, first + "\n    static boolean pair(boolean a, boolean b){return b;}",
        "x", "s/t/0")
    put("same-class-nested", local, _method("return «q|bounce»(left);")
        + "\n    static int «u|bounce»(int n){return n;}", "x", "s/t/0 q/u/0")

    group = "branch"
    put("two-returns-one", local, _method("if (right > 0) return left; return left;"), "x", "s/t/0")
    put("two-returns", local, _method("if (right > 0) return left; return right;"), "x y", "s/t/0,1")
    put("same-writes", local, _method("int z; if (left < 3) z = right; else z = right; return z;"),
        "y", "s/t/1")
    put("different-writes", local, _method("int z = left; if (left > 2) z = right; return z;"),
        "x y", "s/t/0,1")
    put("conditional", call, _method("return right > 0 ? left : right;"), "x y", "s/t/0,1")
    put("same-argument", "return §Brush.«s|pair»(east,east)§;",
        _method("if (right > 0) return left; return right;"), "y", "s/t/0,1")
    put("join-caller", "int n; if (wide) n = west; else n = east; return §Brush.«s|pair»(n, west)§;",
        first, "x y", "s/t/0")
    put("two-sites", "int n; if (wide) n = Brush.«s|pair»(west,east); "
        "else n = Brush.«p|pair»(east,west); return §n§;", first, "x y", "s/t/0 p/t/0")
    put("two-sites-same", "int n; if (wide) n = Brush.«s|pair»(west,east); "
        "else n = Brush.«p|pair»(west,west); return §n§;", first, "x", "s/t/0 p/t/0")

    group = "fixed"
    put("equal-spelling", "return §Brush.«s|pair»(«litA|3», «litB|3»)§;", last, "litB", "s/t/1")
    put("equal-two-returns", local, _method("if (left > 0) return «litA|7»; return «litB|7»;"),
        "litA litB", "s/t/-")
    put("fixed-inside", call, _method("int n = «litA|11»; return n;"), "litA", "s/t/-")
    put("bool-inside", "boolean show = Brush.«s|draw»(); return §show§;",
        "static boolean «t|draw»(){return «litA|true»;}", "litA", "s/t/-", result="boolean")
    put("branch-fixed", local, _method("if (left > 1) return «litA|5»; return left;"),
        "x litA", "s/t/0")
    put("identity-of-equal", "int a=«litA|4»; int b=«litB|4»; int n=Brush.«s|pair»(a,b); return §n§;",
        _method("return left > 0 ? left : right;"), "litA litB", "s/t/0,1")

    group = "protect"
    put("computed", call, _method("return left + right;"))
    put("computed-zero", local, _method("int n = left + 0; return n;"))
    put("computed-arm", local, _method("if (left > 0) return left; return right * 2;"))
    put("computed-bool", "return §Brush.enabled(wide)§;",
        "static boolean enabled(boolean a){return !a;}", result="boolean")
    put("known-value", "return §Brush.pair(2, 4)§;", _method("return left + right;"))
    put("cast", call, _method("return (int)left;"))
    put("widened", "return §Brush.width(west)§;", "static long width(long p){return p;}", result="long")
    put("update", call, _method("left++; return left;"))
    put("loop", local, _method("while (right > 0) { right--; } return left;"))
    put("recursive", call, _method("if (left > 0) return left; return pair(right, left);"))
    put("mutual", local, _method("return Guide.pick(left,right);"),
        extra="static int pick(int a,int b){return Brush.pair(a,b);}")
    put("missing", local, "")
    put("instance", "return §new Brush().pair(west,east)§;",
        "int pair(int a, int b){return a;}")
    put("inherited", local, first, extra="static int other(){return 2;}", helper_header="class Brush extends Guide")
    put("field", call, "static final int LIMIT = 3; " + _method("return LIMIT;"))
    put("not-a-read", "int §side§ = " + pair + "; return side;", first)
    put("ambiguous-owner", call, first, noise="static int spare(){return 2;}", helper_header="class Brush")
    rows[-1]["sources"]["paint/Swatch.java"] = "package paint;\nclass Brush { static int pair(int l,int r){return r;} }\n"
    return rows


def edits():
    """One history, not additional independent examples."""
    rows = []
    caller = "int side = Brush.«s|pair»(west, east); return §side§;"
    for key, body, origins, indices, noise in (
        ("base", "return left;", "x", "0", 2),
        ("unrelated", "return left;", "x", "0", 6),
        ("other-formal", "return right;", "y", "1", 6),
        ("same-identity", "int n = right; return n;", "y", "1", 6),
        ("split", "if (right > 0) return left; return right;", "x y", "0,1", 6),
        ("compute", "return left + right;", "", "", 6),
        ("remove", "", "", "", 6),
        ("restore", "return left;", "x", "0", 2),
    ):
        sources = _sources(caller, _method(body) if body else "", noise="static int shade(){ return %d; }" % noise)
        rows.append(_case(key, "edit", sources, origins, "s/t/" + indices if indices else ""))
    return rows


def inventory():
    rows, history = cases(), edits()
    if (_digest([rows, history]) != FROZEN or len({r["key"] for r in rows}) != len(rows)
            or len({_digest(r["sources"]) for r in rows}) != len(rows)):
        raise ValueError("changed or repeated independent example")
    return dict(sha256=FROZEN, rows=rows, history=history)


def _reference_links(row):
    """Recover coordinate spans around the marked names, never resolve a call."""
    import tree_sitter_java
    from tree_sitter import Language, Parser
    parser = Parser(Language(tree_sitter_java.language()))
    roots = {f: parser.parse(s.encode()).root_node for f, s in row["sources"].items()}

    def owner(mark, kind):
        loc = mark["byteOffset"]
        node = roots[mark["file"]].descendant_for_byte_range(loc["start"], loc["end"])
        if node.parent.type != kind or node.parent.child_by_field_name("name") != node:
            raise ValueError("invalid role anchor")
        return node.parent

    def at(file, node):
        return _point(file, row["sources"][file], node.byte_range)

    result = []
    for edge in row["links"]:
        call = owner(edge["name"], "method_invocation")
        target = owner(edge["target"], "method_declaration")
        source, dest = edge["name"]["file"], edge["target"]["file"]
        args = call.child_by_field_name("arguments").named_children
        params = target.child_by_field_name("parameters").named_children
        returns = []
        pending = [target.child_by_field_name("body")]
        while pending:
            item = pending.pop()
            if item.type == "return_statement":
                returns.append(at(dest, item.named_children[0]))
            else:
                pending.extend(reversed(item.named_children))
        pairs = [dict(index=i, argument=at(source, args[i]),
                      parameter=at(dest, params[i].child_by_field_name("name"))) for i in edge["indices"]]
        result.append(dict(site=at(source, call), target=edge["target"], returns=returns, bindings=pairs))
    return result


def classify(row, answer):
    expected = row["origins"]
    selection = row["selection"]
    if (answer.get("kind") != "return-origins" or answer.get("scope") != "java-static"
            or answer.get("line") != selection["line"]
            or _digest(answer.get("byteOffset")) != _digest(selection["byteOffset"])):
        return "misaligned"
    status = answer.get("status")
    if status == "unknown":
        if (answer.get("complete") is not False or not answer.get("reasons")
                or any(answer.get(k) for k in ("origin", "candidates", "calls", "evidence"))):
            return "invalid-unknown"
        return "missed" if expected else "protected"
    if not expected:
        return "overclaimed"
    unique = len(expected) == 1
    if (answer.get("complete") is not unique or status != ("unique" if unique else "alternatives")
            or bool(answer.get("reasons")) is unique or not answer.get("assumptions")
            or _digest(answer.get("origin")) != _digest(expected[0] if unique else None)):
        return "wrong-origin"
    if sorted(map(_digest, answer.get("candidates", []))) != sorted(map(_digest, expected)):
        return "wrong-set"
    if sorted(map(_digest, answer.get("calls", []))) != sorted(map(_digest, _reference_links(row))):
        return "wrong-edge"
    for location in expected:
        point = {k: v for k, v in location.items() if k != "kind"}
        if dict(role=location["kind"], **point) not in answer.get("evidence", []):
            return "missing-evidence"
    return "unique" if unique else "alternatives"


def _query(view, row, baseline):
    if baseline:
        output = {}
        for key in OLD:
            answer = view.at(FILE, *row["span"], facts=key)
            if any(answer.get(k) != v for k, v in row["selection"].items()):
                output[key] = "misaligned"
            else:
                fact = answer["facts"][key]
                output[key] = "complete" if fact.get("complete") is True and not fact.get("reasons") else "open"
        from jstring.direct_calls import Unresolved
        view._ensure_resolver()
        calls = []
        for source in row["sources"]:
            pending = [view.evaluator.root_of(source)]
            while pending:
                node = pending.pop()
                if node.type == "method_invocation":
                    try:
                        target = view._resolver.resolve(source, node)
                    except Unresolved:
                        calls.append(None)
                    else:
                        name = target.unit.child_by_field_name("name")
                        calls.append(_point(target.file, row["sources"][target.file], name.byte_range))
                pending.extend(reversed(node.named_children))
        return dict(output, direct=calls)
    from jstring.inspection import FACTS
    if NEW in FACTS:
        return view.at(FILE, *row["span"], facts=NEW)["facts"][NEW]
    from jstring.return_origins import describe
    from jstring.structure import enclosing
    node = view.evaluator.exact_node(FILE, *row["span"])
    return describe(view._ensure_flow(), FILE, node, view._unit(enclosing(node), "java"))


def measure(*, baseline=False, reverse=False):
    import jstring
    root = Path(jstring.__file__).parent
    digest = engine_digest(root)
    if baseline and digest != BASELINE:
        raise ValueError("changed baseline engine")
    data = inventory()
    records, history, timings = [], [], Counter()

    def run(row, previous=None, *, edit=False):
        view, result = None, dict(key=row["key"], group=row["group"])
        lane = ("updated" if previous else "edit-cold") if edit else "cold"
        try:
            start = perf_counter_ns()
            view = (previous.updated(row["sources"]) if previous else jstring.Inspector(row["sources"]))
            first = _query(view, row, baseline)
            timings[lane] += perf_counter_ns() - start
            result["answer"] = deepcopy(first)
            start = perf_counter_ns()
            again = _query(view, row, baseline)
            timings[lane + "-repeat"] += perf_counter_ns() - start
            if result["answer"] != again:
                result["grade"] = "unstable"
            else:
                result["grade"] = "observed" if baseline else classify(row, first)
        except Exception as exc:
            result.update(grade="error", reason=type(exc).__name__)
        return view, result

    for row in reversed(data["rows"]) if reverse else data["rows"]:
        records.append(run(row)[1])
    records.sort(key=lambda r: r["key"])
    previous, saved = None, []
    for row in data["history"]:
        view, current = run(row, previous, edit=True)
        previous = view
        saved.append((row, view, current))
        current["coldEqual"] = current == run(row, edit=True)[1] if len(saved) > 1 else None
        history.append(current)
    for row, view, result in saved:
        try:
            result["unchanged"] = result.get("answer") == _query(view, row, baseline)
        except Exception:
            result["unchanged"] = False
    if engine_digest(root) != digest:
        raise ValueError("engine changed")
    summary = {}
    if baseline:
        for key in OLD:
            summary[key] = Counter(r.get("answer", {}).get(key, "error") for r in records)
        summary["direct"] = Counter("bound" if t else "unresolved"
                                    for r in records for t in r.get("answer", {}).get("direct", []))
    return dict(inputsSha256=FROZEN, engineSha256=digest, baseline=baseline, reverse=reverse,
                totals=Counter(x["grade"] for x in records), baselineFacts=summary,
                timesMs={k: round(v / 1e6, 3) for k, v in timings.items()},
                historyGrades=Counter(x["grade"] for x in history),
                equivalent=sum(x.get("coldEqual") is True for x in history),
                unchanged=sum(x["unchanged"] for x in history),
                rowsSha256=_digest([records, history]), rows=records, history=history)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "baseline", "candidate"))
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = inventory() if args.mode == "freeze" else measure(baseline=args.mode == "baseline", reverse=args.reverse)
    _save(args.out, result)
    print(json.dumps({k: v for k, v in result.items() if k not in {"rows", "history"}}, sort_keys=True))


if __name__ == "__main__":
    main()
