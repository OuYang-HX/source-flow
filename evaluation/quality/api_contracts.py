"""One independent maintenance question per Java teaching call. Text only."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns


def _point(files, text):
    raw = text.encode()
    matches = [(path, src.encode()) for path, src in files.items() if text in src]
    if len(matches) != 1 or matches[0][1].count(raw) != 1:
        raise ValueError("ambiguous exercise marker")
    path, source = matches[0]
    start = source.index(raw)
    return dict(file=path, start=start, end=start + len(raw), line=source[:start].count(b"\n") + 1)


def cases():
    """Labels are attached to handwritten declarations, never to resolver output."""
    items = []

    def add(key, question, verdict, caller, target=None, *, extra=None, marked=None,
            blocked=(), versions=(), targets=(), missing=(), complete=True):
        left, call, right = caller.split("§")
        before = "// 画板\n" + left
        files = {"Panel.java": before + call + right + "\n", **(extra or {})}
        pos = dict(file="Panel.java", start=len(before.encode()), end=len((before + call).encode()),
                   line=before.count("\n") + 1)
        contract = None
        if question == "prohibition":
            contract = dict(complete=complete, blocked=[_point(files, t) for t in blocked])
        if question == "availability":
            rows = [dict(declaration=_point(files, d), version=v, present=present)
                    for d, table in versions for v, present in table]
            contract = dict(complete=complete, targets=list(targets), rows=rows)
        items.append(dict(key=key, files=files, position=pos, question=question, contract=contract,
                          expected=verdict, declaration=_point(files, target) if target else None,
                          marker=_point(files, marked) if marked else None, missing=list(missing)))

    def mark(key, verdict, source, target=None, **other):
        add(key, "deprecation", verdict, source, target, **other)

    # Only the resolved method's own standard annotation counts.
    method = "@Deprecated static int blend(int x){return x;}"
    mark("simple", "marked", "class Panel { " + method + " int cell(){return §blend(4)§;} }",
         method, marked="@Deprecated")
    annotation = '@java.lang.Deprecated(since="2", forRemoval=true)'
    method = annotation + " public static int glow(int x){return x;}"
    mark("qualified", "marked", "class Panel {int cell(){return §Ink.glow(3)§;}}", method,
         extra={"Ink.java": "class Ink {" + method + "}\n"}, marked=annotation)
    old = "@Deprecated static int label(int x){return x;}"
    new = "static int label(String text){return 0;}"
    for suffix, actual, selected, verdict in (("number", "7", old, "marked"),
                                              ("text", '"warm"', new, "unmarked")):
        mark("overload-" + suffix, verdict,
             "class Panel {" + old + new + " int cell(){return §label(" + actual + ")§;}}",
             selected, marked="@Deprecated" if selected == old else None)
    method = "@Deprecated public static int line(int n){return n;}"
    mark("static-import", "marked",
         "package view; import static studio.Paint.line; class Panel {int size(){return §line(2)§;}}",
         method, extra={"studio/Paint.java": "package studio; public class Paint {" + method + "}\n"},
         marked="@Deprecated")
    method = "@Deprecated int fade(){return 2;}"
    mark("closed-instance", "marked", "final class Shade {" + method
         + "} class Panel {int size(Shade brush){return §brush.fade()§;}}", method, marked="@Deprecated")
    method = "static @Deprecated() int iris(){return 0;}"
    mark("empty-annotation", "marked", "import java.lang.Deprecated; class Panel {" + method
         + " int cell(){return §iris()§;}}", method, marked="@Deprecated()")
    method = "static int sunset(){return 1;}"
    mark("spelling", "unmarked", "class Panel {" + method + " int cell(){return §sunset()§;}}", method)
    method = "static int dot(){return 3;}"
    mark("other-class", "unmarked", "class Stamp {@Deprecated static int dot(){return 1;}}"
         "class Panel {" + method + " int cell(){return §Panel.dot()§;}}", method)
    method = 'static String caption(){return "@Deprecated";}'
    mark("non-code", "unmarked", "class Panel {/* @Deprecated */" + method
         + " String cell(){return §caption()§;}}", method)
    method = "static int edge(@Deprecated int n){return n;}"
    mark("on-parameter", "unmarked", "class Panel {" + method + " int size(){return §edge(1)§;}}", method)
    method = "static int rim(){return 3;}"
    mark("on-class", "unmarked", "@Deprecated class Ink {" + method
         + "} class Panel {int cell(){return §Ink.rim()§;}}", method)
    method = "@Deprecated static int tint(){return 3;}"
    mark("custom-annotation", "unknown", "@interface Deprecated {} class Panel {" + method
         + " int cell(){return §tint()§;}}", method)
    mark("external-annotation", "unknown", "import paints.Deprecated; class Panel {" + method
         + " int row(){return §tint()§;}}", method,
         extra={"paints/Deprecated.java": "package paints; public @interface Deprecated {}\n"})
    mark("open-import", "unknown", "import paints.*; class Panel {" + method
         + " int cells(){return §tint()§;}}", method)
    mark("open-override", "unknown", "class Brush {@Deprecated int edge(){return 2;}}"
         "class Panel {int cell(Brush b){return §b.edge()§;}}")
    mark("absent-method", "unknown", "class Panel {int cell(){return §Missing.tint(3)§;}}")
    mark("duplicate-owner", "unknown", "class Panel {int cell(){return §Dye.tone()§;}}",
         extra={"One.java": "class Dye {@Deprecated static int tone(){return 2;}}\n",
                "Two.java": "class Dye {static int tone(){return 3;}}\n"})
    mark("nonexact-type", "unknown", "class Panel {@Deprecated static long tone(long x){return x;}"
         "long cell(){return §tone(3)§;}}")

    # Project membership is independent of origin, annotations and similar names.
    def project(key, verdict, source, target, blocked=(), **other):
        add(key, "prohibition", verdict, source, target, blocked=blocked, **other)

    method = "static int pixel(int v){return v;}"
    project("blocked", "prohibited", "class Panel {" + method + " int cell(){return §pixel(8)§;}}",
            method, (method,))
    a = "static int pad(int n){return n;}"
    b = "static int pad(boolean wide){return 1;}"
    for suffix, arg, target, verdict in (("flag", "true", b, "prohibited"),
                                          ("count", "4", a, "not-prohibited")):
        project("rule-overload-" + suffix, verdict,
                "class Panel {" + a + b + " int cell(){return §pad(" + arg + ")§;}}", target, (b,))
    method = "public static String name(String value){return value;}"
    project("blocked-import", "prohibited",
            'package view; import palette.Names; class Panel {String c(){return §Names.name("blue")§;}}',
            method, (method,), extra={"palette/Names.java": "package palette; public class Names {" + method + "}\n"})
    method = "private int stroke(){return 4;}"
    project("blocked-instance", "prohibited", "class Panel {" + method + " int c(){return §this.stroke()§;}}",
            method, (method,))
    method = "@Deprecated static int ring(){return 2;}"
    project("marked-but-allowed", "not-prohibited", "class Panel {" + method + " int c(){return §ring()§;}}",
            method)
    a = "static int arc(){return 1;}"
    b = "static int arc(){return 7;}"
    project("other-owner", "not-prohibited", "class Icon {" + a + "} class Panel {" + b
            + " int c(){return §Panel.arc()§;}}", b, (a,))
    method = "static int width(){return 8;}"
    project("other-policy", "not-prohibited", "class Panel {" + method + " int row(){return §width()§;}}",
            method, (a, b), extra={"Brush.java": "class Brush {" + a + "} class Badge {" + b + "}\n"})
    project("partial-blocked", "unknown", "class Panel {" + method + " int c(){return §width()§;}}",
            method, (method,), complete=False)
    project("partial-empty", "unknown", "class Panel {" + method + " int d(){return §width()§;}}",
            method, complete=False)
    project("duplicate-rule", "unknown", "class Panel {" + method + " int e(){return §width()§;}}",
            method, (method, method))
    method = "static int spots(int... n){return 0;}"
    project("unsupported-target", "unknown", "class Panel {" + method + " int c(){return §spots(1,2)§;}}",
            None, (method,))

    # Closed classroom version tables, including explicit negatives.
    def versions(key, verdict, fn, body, table, targets=(1, 2, 3), *, missing=(), extra="", rows=(),
                 complete=True, header="int cell(int edition)"):
        method = f"static int {fn}(){{return 2;}}"
        caller = "class Panel {" + method + extra + " " + header + "{" + body.replace("$", "§" + fn + "()§") + "}}"
        add(key, "availability", verdict, caller, method, versions=((method, table), *rows),
            targets=targets, missing=missing, complete=complete)

    added = ((1, False), (2, True), (3, True))
    all_three = ((1, True), (2, True), (3, True))
    versions("introduced", "unavailable", "oval", "return $;", added, missing=(1,))
    versions("removed", "unavailable", "square", "return ($);", ((1, True), (2, False), (3, False)),
             missing=(2, 3))
    versions("gap", "unavailable", "disc", "return $;", ((1, True), (2, False), (3, True)),
             targets=(3, 1, 2), missing=(2,))
    other = "static int frame(int n){return n;}"
    versions("versions-overload", "unavailable", "frame", "return $;", added, extra=other,
             rows=((other, all_three),), missing=(1,))
    method = "public static int mark(){return 3;}"
    add("platform-import", "availability", "unavailable",
        "package view; import static kit.Shape.mark; class Panel {int c(){return §mark()§;}}",
        method, extra={"kit/Shape.java": "package kit; public class Shape {" + method + "}\n"},
        versions=((method, ((1, True), (3, False), (4, True))),), targets=(3, 4), missing=(3,))
    versions("all-present", "available", "box", "return $;", all_three)
    versions("subset", "available", "strip", "return $;", added, targets=(2, 3))
    versions("one-target", "available", "arch", "return $;", added, targets=(2,))
    method = "@Deprecated static int band(){return 2;}"
    add("marked-but-present", "availability", "available",
        "class Panel {" + method + " int c(){return §band()§;}}", method,
        versions=((method, all_three),), targets=(1, 2))
    versions("conditional", "unknown", "row", "if(edition>=2) return $; return 0;", added)
    versions("early-return", "unknown", "bar", "if(edition<2) return 0; return $;", added)
    versions("alternative", "unknown", "chip", "return edition<2 ? 0 : $;", added)
    versions("handler", "unknown", "trim", "try{return $;}catch(Exception ignored){return 0;}", added)
    versions("caller-annotation", "unknown", "rail", "return $;", added,
             header="@FromSecond int cell(int edition)", extra="@interface FromSecond {}")
    versions("missing-row", "unknown", "kite", "return $;", ((1, False), (3, True)))
    versions("incomplete", "unknown", "petal", "return $;", added, complete=False)
    versions("duplicate-cell", "unknown", "crest", "return $;", (*added, (2, False)))
    versions("single-version", "unknown", "edge", "return $;", ((2, False),), targets=(2,))
    versions("unlisted-target", "unknown", "mark", "return $;", added, targets=(1, 4))
    return items


def inventory(rows):
    sites = {(tuple(sorted(row["files"].items())), row["position"]["start"], row["position"]["end"])
             for row in rows}
    if len(sites) != len(rows) or len({r["key"] for r in rows}) != len(rows):
        raise ValueError("duplicate exercise")
    digest = sha256(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return dict(sha256=digest, sites=len(rows), questions=Counter(r["question"] for r in rows),
                labels={q: Counter(r["expected"] for r in rows if r["question"] == q)
                        for q in ("deprecation", "prohibition", "availability")})


def _location(site):
    return dict(file=site["file"], line=site["line"], byteOffset=dict(start=site["start"], end=site["end"]))


def _contract(ev, spec):
    from jstring.api_contracts import Declaration, Platform, Prohibition

    def at(p):
        node = ev.exact_node(p["file"], p["start"], p["end"])
        if not node or node.type != "method_declaration":
            raise ValueError("bad exercise declaration")
        return Declaration(p["file"], node)

    if spec is None:
        return None
    if "blocked" in spec:
        return Prohibition(tuple(at(s) for s in spec["blocked"]), complete=spec["complete"])
    rows = tuple((at(r["declaration"]), r["version"], r["present"]) for r in spec["rows"])
    return Platform(tuple(spec["targets"]), rows, complete=spec["complete"])


def query(files, selected, spec, mode):
    from jstring import Inspector
    from jstring.dataflow import DataFlow
    from jstring.direct_calls import Unresolved
    from jstring.structure import enclosing, position
    from jstring.typed_calls import TypedCalls

    view = Inspector(files)
    ev = view.evaluator
    file = selected["file"]
    node = ev.exact_node(file, selected["start"], selected["end"])
    if not node or node.type != "method_invocation":
        raise ValueError("bad exercise call")
    resolver = TypedCalls(ev, unit_for=view._unit)
    if mode == "baseline":
        try:
            target = resolver.resolve(file, node)
            return dict(file=target.file, **position(target.unit))
        except Unresolved:
            return None
    from jstring.api_contracts import describe
    flow = DataFlow(ev, resolver, view._unit)
    return describe(flow, file, node, view._unit(enclosing(node), "java"), contract=_contract(ev, spec))


def score(row, fact):
    site = _location(row["position"])
    question = row["question"]
    if (fact.get("kind") != "java-api-contract" or fact.get("question") != question
            or fact.get("byteOffset") != site["byteOffset"] or fact.get("line") != site["line"]):
        return "invalid"
    if fact.get("complete") is False:
        if fact.get("verdict") != "unknown" or not fact.get("reasons") or "missingVersions" in fact:
            return "invalid"
        return "abstained" if row["expected"] == "unknown" else "missed"
    if fact.get("complete") is not True or fact.get("reasons") != [] or fact.get("verdict") == "unknown":
        return "invalid"
    if fact.get("verdict") != row["expected"]:
        return "wrong"
    decl = _location(row["declaration"])
    if fact.get("declaration") != decl:
        return "wrong-declaration"
    proof = fact.get("evidence", [])

    def has(role, pos):
        return any(e.get("role") == role and all(e.get(k) == v for k, v in pos.items()) for e in proof)

    if not has("call", site) or not has("declaration", decl):
        return "invalid"
    if row["marker"] and not has("deprecation", _location(row["marker"])):
        return "wrong-marker"
    if question == "prohibition" and not has("prohibition", decl):
        return "invalid"
    if question == "availability":
        if (not has("availability", decl) or fact.get("missingVersions") != row["missing"]
                or fact.get("targetVersions") != sorted(row["contract"]["targets"])):
            return "wrong-versions"
    elif "missingVersions" in fact:
        return "invalid"
    return "matched"


def run(mode):
    rows = cases()
    result = dict(mode=mode, inventory=inventory(rows))
    if mode == "inventory":
        return result
    out = []
    start = perf_counter_ns()
    for row in rows:
        try:
            value = query(row["files"], row["position"], row["contract"], mode)
            if mode == "baseline":
                if value is None:
                    grade = "unresolved"
                elif row["declaration"] and value == _location(row["declaration"]):
                    grade = "target-only"
                else:
                    grade = "unverified"
            else:
                grade = score(row, value)
        except Exception as exc:
            value, grade = dict(exception=type(exc).__name__), "error"
        out.append(dict(key=row["key"], question=row["question"], grade=grade, fact=value))
    result["elapsedMs"] = round((perf_counter_ns() - start) / 1e6, 3)
    result["byQuestion"] = {q: Counter(o["grade"] for o in out if o["question"] == q)
                            for q in result["inventory"]["questions"]}
    return dict(result, rows=out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("inventory", "baseline", "candidate"), default="inventory")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    report = run(args.mode)
    if args.out:
        with args.out.open("x", encoding="utf-8") as stream:
            json.dump(cases() if args.mode == "inventory" else report, stream, indent=2, sort_keys=True)
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}, sort_keys=True))
