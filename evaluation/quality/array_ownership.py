"""Handwritten classroom array graphs and independent-copy requirements."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

_SHARED = ("same", "not-independent")
_COPY = ("distinct", "proven")
_FRESH = ("distinct", "unproven")
_OPEN = ("unknown", "unproven")


def _strip(code, marker):
    before, selected, after = code.split(marker)
    start = len(before.encode())
    point = dict(start=start, end=start + len(selected.encode()), line=before.count("\n") + 1)
    return before + selected + after, point


def cases():
    """~ denotes the field, ^ the original parameter, § the observation site."""
    rows = []

    def add(key, direction, answer, decl, method, *, default=None, extra="", imports=""):
        src = imports + "// 窗格\nclass Canvas {\n    " + decl + "\n    " + method + "\n" + extra + "}\n"
        src, field = _strip(src, "~")
        parameter = None
        if direction == "store":
            src, parameter = _strip(src, "^")
        src, point = _strip(src, "§")
        plain = answer if default is None else default
        verdict = "shared" if answer == _SHARED else "satisfied" if answer == _COPY else "unknown"
        rows.append(dict(key=key, direction=direction, file="Canvas.java", source=src, field=field,
                         parameter=parameter, site=point, plain=plain, expected=answer, verdict=verdict))

    def out(key, answer, body, *, typ="int", field=None, header=None, **other):
        decl = field or f"private {typ}[] ~tones~ = new {typ}[3];"
        head = header or f"public {typ}[] shades()"
        add(key, "return", answer, decl, head + " { " + body + " }", **other)

    def put(key, answer, body, *, typ="int", field=None, header=None, **other):
        decl = field or f"private {typ}[] ~points~;"
        head = header or f"public void colors({typ}[] ^row^)"
        add(key, "store", answer, decl, head + " { " + body + " }", **other)

    out("field", _SHARED, "§return tones;§")
    out("qualified", _SHARED, "§return (this.tones);§", typ="byte")
    out("aliases", _SHARED, "char[] copy=tones; char[] b=copy; §return b;§", typ="char")
    out("rebound-local", _SHARED, "short[] b=tones.clone(); b=tones; §return b;§", typ="short")
    out("rebound-field", _SHARED, "tones=new float[2]; §return tones;§", typ="float")
    out("stored-copy", _SHARED, "this.tones=tones.clone(); §return this.tones;§", typ="long")
    out("renamed", _SHARED, "boolean[] detached=this.band; §return detached;§",
        typ="boolean", field="private final boolean[] ~band~=new boolean[]{true};")
    out("clone", _COPY, "§return tones.clone();§", typ="double")
    out("alias-clone", _COPY, "int[] label=tones; §return (label).clone();§")
    out("copy-alias", _COPY, "int[] alias=tones.clone(); int[] data=alias; §return data;§")
    out("chain", _COPY, "§return this.tones.clone().clone();§")
    out("reassigned", _COPY, "int[] a=tones; a=(a.clone()); §return a;§")
    out("brackets", _COPY, "short v[]=samples; §return v.clone();§", typ="short",
        field="private short ~samples~[]=new short[1];")
    out("full-length", _COPY, "§return java.util.Arrays.copyOf(tones, tones.length);§")
    out("length-alias", _COPY, "int[] a=tones; §return Arrays.copyOf(a, this.tones.length);§",
        imports="import java.util.Arrays;\n")
    out("new-storage", _FRESH, "§return new int[tones.length];§")
    out("literal-storage", _FRESH, "int[] a={1,2,3}; §return a;§")
    out("old-reference", _FRESH, "int[] old=tones; tones=new int[1]; §return old;§")
    out("old-copy", _FRESH, "int[] old=tones.clone(); tones=new int[1]; §return old;§")
    out("choose-field", _COPY, "§return warm.clone();§", field="private int[] ~warm~=new int[1];"
        " private int[] cool=new int[1];", default=_OPEN)
    out("possible-alias", _OPEN, "§return other;§", field="private int[] ~tones~=new int[1];"
        " private int[] other=new int[1];")
    out("local-shadow", _OPEN, "§return tones;§", header="public int[] shades(int[] tones)")
    out("only-private", _OPEN, "§return this.tones;§", header="private int[] shades()")
    out("visible-field", _OPEN, "§return tones;§", field="public int[] ~tones~=new int[2];")
    out("branch", _OPEN, "if(small) §return tones;§ return tones.clone();",
        header="public int[] shades(boolean small)")
    out("finally", _OPEN, "try { §return tones;§ } finally { tones=new int[1]; }")
    out("helper", _OPEN, "§return duplicate(tones);§", extra="    int[] duplicate(int[] x){return x;}\n")
    out("wrong-copy-length", _OPEN, "§return java.util.Arrays.copyOf(tones, 1);§")
    out("element-write", _OPEN, "int[] out=tones.clone(); out[0]=7; §return out;§")
    out("grid", _OPEN, "§return tones.clone();§", field="private int[][] ~tones~=new int[2][2];",
        header="public int[][] shades()")
    out("objects", _OPEN, "§return tones.clone();§", typ="String")
    out("absent", _OPEN, "§return null;§")

    put("parameter", _SHARED, "§points=row§;")
    put("same-name", _SHARED, "§this.points=points§;", header="public void colors(byte[] ^points^)", typ="byte")
    put("param-alias", _SHARED, "short[] a=row; short[] b=a; §this.points=b§;", typ="short")
    put("saved-parameter", _SHARED, "int[] a=row; row=row.clone(); §points=a§;")
    put("first-assignment", _SHARED, "§this.points=row§; this.points=this.points.clone();")
    put("constructor", _SHARED, "§this.points=row§;", header="public Canvas(char[] ^row^)", typ="char")
    put("input-clone", _COPY, "§points=row.clone()§;", typ="boolean")
    put("param-rebound", _COPY, "row=row.clone(); §points=row§;", typ="long")
    put("copy-chain", _COPY, "double[] temp=row.clone(); §points=temp.clone()§;", typ="double")
    put("after-store", _COPY, "points=row; §this.points=points.clone()§;", typ="float")
    put("in-length", _COPY, "int[] a=row; §points=java.util.Arrays.copyOf(row,a.length)§;")
    put("constructor-copy", _COPY, "§this.points=row.clone()§;", header="public Canvas(int ^row^[])")
    put("entry-replaced", _FRESH, "row=new int[3]; §points=row§;")
    put("new-from-size", _FRESH, "§points=new int[row.length]§;")
    put("choose-parameter", _SHARED, "§points=second§;", header="public void colors(int[] first,int[] ^second^)",
        default=_OPEN)
    put("other-parameter", _OPEN, "first=second; §points=first§;",
        header="public void colors(int[] ^first^,int[] second)")
    put("nonpublic", _OPEN, "§points=row§;", header="void colors(int[] ^row^)")
    put("nonprivate", _OPEN, "§points=row§;", field="protected int[] ~points~;")
    put("shadowed-field", _OPEN, "int[] points=null; §points=row§;")
    put("parameter-target", _OPEN, "§points=points.clone()§;", header="public void colors(int[] ^points^)")
    put("test-path", _OPEN, "if(ready) §points=row§;", header="public void colors(int[] ^row^,boolean ready)")
    put("prior-branch", _OPEN, "if(compact) row=row.clone(); §points=row§;",
        header="public void colors(int[] ^row^,boolean compact)")
    put("prior-call", _OPEN, "touch(); §points=row§;", extra="    void touch(){}\n")
    put("lookalike", _OPEN, "§points=Arrays.copyOf(row,row.length)§;",
        extra="    static class Arrays {static int[] copyOf(int[] x,int n){return x;}}\n")
    put("object-input", _OPEN, "§points=row.clone()§;", typ="String")
    put("matrix-input", _OPEN, "§points=row.clone()§;", field="private byte[][] ~points~;",
        header="public void colors(byte[][] ^row^)")
    put("null-input", _OPEN, "§points=null§;")
    return rows


def inventory(rows):
    if len({(r["source"], r["site"]["start"]) for r in rows}) != len(rows):
        raise ValueError("duplicate source and site")
    if len({r["key"] for r in rows}) != len(rows):
        raise ValueError("duplicate exercise key")
    digest = sha256(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    result = dict(sha256=digest, sites=len(rows))
    for direction in ("return", "store"):
        group = [r for r in rows if r["direction"] == direction]
        result[direction] = dict(sites=len(group), default=Counter(r["plain"][0] for r in group),
                                 targeted=Counter(r["expected"][0] for r in group),
                                 verdict=Counter(r["verdict"] for r in group))
    return result


def _span(pos):
    return dict(start=pos["start"], end=pos["end"])


def _location(row, key):
    return dict(file=row["file"], line=row[key]["line"], byteOffset=_span(row[key]))


def query(file, source, site, reference):
    from jstring import Inspector
    from jstring.array_ownership import IndependentCopy, describe
    from jstring.dataflow import DataFlow
    from jstring.structure import enclosing
    from jstring.typed_calls import TypedCalls

    view = Inspector({file: source})
    ev = view.evaluator
    node = ev.exact_node(file, site["start"], site["end"])
    origin = ev.exact_node(file, reference["start"], reference["end"])
    if not node or node.type not in {"return_statement", "assignment_expression"}:
        raise ValueError("not an observation site")
    if not origin or origin.type != "identifier":
        raise ValueError("not an origin identifier")
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    unit = view._unit(enclosing(node), "java")
    args = flow, file, node, unit
    plain = describe(*args)
    compared = describe(*args, contract=IndependentCopy(file, node, origin))
    if plain != describe(*args):
        raise ValueError("comparison changed default facts")
    return plain, compared


def score(row, fact, explicit):
    if (fact.get("kind") != "array-ownership" or fact.get("direction") != row["direction"]
            or fact.get("byteOffset") != _span(row["site"]) or fact.get("line") != row["site"]["line"]
            or ("verdict" in fact) != explicit):
        return "invalid"
    expected = row["expected"] if explicit else row["plain"]
    identity, copy = fact.get("identity"), fact.get("copy")
    if (identity, copy) not in {_SHARED, _COPY, _FRESH, _OPEN}:
        return "invalid"
    if explicit and fact["verdict"] != row["verdict"]:
        return "missed" if fact["verdict"] == "unknown" else "wrong"
    if (identity, copy) != expected:
        return "missed" if identity == "unknown" else "wrong"
    complete = identity != "unknown" and (not explicit or row["verdict"] != "unknown")
    if (fact.get("complete") is not complete or not isinstance(fact.get("reasons"), list)
            or bool(fact["reasons"]) == complete):
        return "invalid"
    if identity == "unknown":
        return "abstained"
    if not fact.get("assumptions") or not fact.get("evidence"):
        return "invalid"
    for key in ("field", "parameter") if row["direction"] == "store" else ("field",):
        if fact.get(key) != _location(row, key):
            return "wrong-declaration"
    if copy == "proven" and not any(e.get("role") == "copy" for e in fact["evidence"]):
        return "invalid"
    return "matched" if complete else "identity-only"


def run():
    rows = cases()
    details = []
    start = perf_counter_ns()
    for row in rows:
        try:
            plain, checked = query(row["file"], row["source"], row["site"], row["parameter"] or row["field"])
            result = dict(default=score(row, plain, False), contract=score(row, checked, True),
                          facts=plain, comparison=checked)
        except Exception as exc:
            result = dict(default="error", contract="error", exception=type(exc).__name__)
        details.append(dict(key=row["key"], direction=row["direction"], **result))
    elapsed = (perf_counter_ns() - start) / 1e6
    grades = {d: {k: Counter(r[k] for r in details if r["direction"] == d) for k in ("default", "contract")}
              for d in ("return", "store")}
    return dict(inventory=inventory(rows), grades=grades, elapsedMs=round(elapsed, 3), rows=details)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("inventory", "candidate"), default="inventory")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    report = run() if args.mode == "candidate" else dict(inventory=inventory(cases()))
    if args.out:
        with args.out.open("x", encoding="utf-8") as stream:
            json.dump(report if args.mode == "candidate" else cases(), stream, sort_keys=True, indent=2)
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}, sort_keys=True))
