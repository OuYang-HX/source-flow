"""Drawing exercises. Oracle rows are authored independently of source parsing."""

import hashlib
import json


def cases():
    rows = []

    def add(key, family, args, body, oracle, extra=""):
        java = key.startswith("j")
        names = args.split()
        parameters = ", ".join("boolean " + a if java else a + " bool" for a in names)
        if java:
            box = extra or 'static class Box { String ink; String mark = "p"; }'
            source = (
                "class Sheet {\n    " + box + "\n"
                "    static String paint(" + parameters + ") {\n"
                + "".join("        " + line + "\n" for line in body.splitlines())
                + "        return tone;\n    }\n}\n"
            )
        else:
            source = (
                "package sheet\n\n" + extra + "\n\nfunc paint(" + parameters + ") string {\n"
                + "".join("\t" + line + "\n" for line in body.splitlines())
                + "\treturn tone\n}\n"
            )
        start = source.encode().rindex(b"tone")
        outputs = None if oracle is None else [
            None if word == "-" else word for word in oracle.split()
        ]
        expected = "unknown" if outputs is None else (
            "fixed" if len(set(outputs) - {None}) == 1 else "varies"
        )
        rows.append(dict(
            id="sheets-" + key, family="sheets-" + family,
            model="holder" if java else "go-text", language="java" if java else "go",
            file="Sheet.java" if java else "sheet.go", source=source,
            start=start, end=start + 4, inputs=len(names),
            group="protection" if oracle is None else "regular",
            split="calibration" if key[1] == "c" else "heldout",
            expected=expected, outputs=outputs,
        ))

    add("jc01", "initializer-through-alias", "x", '''Box a = new Box();
Box b = a;
String tone = b.mark;''', "p p")
    add("jc02", "rewrite-through-view", "x", '''Box a = new Box();
a.ink = "r";
var b = a;
if (x) { b.ink = "b"; }
String tone = a.ink;''', "r b")
    add("jc03", "detach-before-write", "x", '''Box a = new Box();
Box b = a;
b = new Box();
if (x) { b.mark = "g"; }
String tone = a.mark;''', "p p")
    add("jc04", "read-selected-instance", "x", '''Box a = new Box();
Box b = new Box();
a.ink = "g";
b.ink = "y";
Box view = x ? a : b;
String tone = view.ink;''', "y g")
    add("jc05", "selected-write-readback", "x", '''Box a = new Box();
Box b = new Box();
var view = x ? a : b;
view.ink = "青";
String tone = view.ink;''', "青 青")
    add("jc06", "cross-field-copy", "x", '''Box a = new Box();
if (x) { a.mark = "o"; }
a.ink = a.mark;
a.mark = "z";
String tone = a.ink;''', "p o")
    add("jc07", "branch-total-write", "x", '''Box a = new Box();
if (x) { a.ink = "p"; } else { a.ink = a.mark; }
String tone = a.ink;''', "p p")
    add("jc08", "pair-stamp", "x y", '''Box a = new Box();
Box b = new Box();
if (x) { a.mark = "a"; }
if (y) { b.mark = "b"; }
String tone = a.mark + b.mark;''', "pp ap pb ab")
    add("jc09", "guarded-first-write", "x y", '''Box a = new Box();
if (x && !y) { return "skip"; }
a.ink = "v";
String tone = a.ink;''', "v - v v")
    add("jc10", "conditional-detachment", "x", '''Box a = new Box();
var b = a;
if (x) { b = new Box(); }
a.mark = "r";
String tone = b.mark;''', "r p")
    add("jc11", "snapshot-before-mutation", "x", '''Box a = new Box();
String tone = a.mark;
if (x) { a.mark = "r"; }''', "p p")
    add("jc12", "layered-self-append", "x y", '''Box a = new Box();
a.ink = "a";
if (x || y) { a.ink = a.ink + "b"; }
if (y) { a.ink = a.ink + a.mark; }
String tone = a.ink;''', "a ab abp abp")
    add("jc13", "missing-else-store", "x", '''Box a = new Box();
if (x) { a.ink = "r"; }
String tone = a.ink;''', None)
    add("jc14", "constructor-initialization", "x", '''Box a = new Box();
String tone = a.mark;''', None, 'static class Box { String mark; Box() { mark = "a"; } }')
    add("jc15", "external-pigment", "x", '''Box a = new Box();
a.ink = Palette.color(x);
String tone = a.ink;''', None)

    add("jh01", "opposite-view-isolation", "x", '''Box a = new Box();
Box b = new Box();
Box w = x ? a : b;
Box r = x ? b : a;
w.mark = "g";
String tone = r.mark;''', "p p")
    add("jh02", "independent-view-intersection", "x y", '''Box a = new Box();
Box b = new Box();
Box w = x ? a : b;
Box r = y ? a : b;
w.mark = "g";
String tone = r.mark;''', "g p p g")
    add("jh03", "shadowed-branch-store", "x y", '''Box a = new Box();
var b = a;
if (x && y) { b.ink = "a"; } else { a.ink = "s"; }
b.ink = "k";
String tone = a.ink;''', "k k k k")
    add("jh04", "swap-handles", "x", '''Box a = new Box();
Box b = new Box();
a.mark = "r";
if (x) { Box tmp = a; a = b; b = tmp; }
String tone = a.mark + b.mark;''', "rp pr")
    add("jh05", "surviving-old-owner", "x", '''Box a = new Box();
a.ink = "k";
var b = a;
var c = b;
if (x) { a = new Box(); } else { b = new Box(); }
String tone = c.ink;''', "k k")
    add("jh06", "early-exit-between-strokes", "x y z", '''Box a = new Box();
a.ink = "v";
if (x) { a.ink = "w"; }
if (y && !z) { return a.ink; }
if (z) { a.mark = a.ink; }
String tone = a.ink + a.mark;''', "vp wp - - vv ww vv ww")
    add("jh07", "equal-reassembled-string", "x", '''Box a = new Box();
if (x) { a.ink = "ab"; a.mark = "c"; }
else { a.ink = "a"; a.mark = "bc"; }
String tone = a.ink + a.mark;''', "abc abc")
    add("jh08", "three-owner-selection", "x y", '''Box a = new Box();
Box b = new Box();
Box c = new Box();
b.mark = "b";
c.mark = "c";
Box r = a;
if (x) { r = b; }
if (y) { r = c; }
String tone = r.mark;''', "p b c c")
    add("jh09", "exit-removes-other-color", "x y", '''Box a = new Box();
if (x || !y) { a.mark = "b"; }
if (!x && y) { return "blank"; }
String tone = a.mark;''', "b b - b")
    add("jh10", "propagate-between-owners", "x y", '''Box a = new Box();
Box b = new Box();
if (x) { a.mark = "m"; }
b.ink = a.mark + "k";
if (y) { a.mark = b.ink; }
String tone = a.mark;''', "p m pk mk")
    add("jh11", "branch-owner-allocation", "x", '''Box a;
if (x) { a = new Box(); a.ink = a.mark; }
else { a = new Box(); a.ink = "p"; }
String tone = a.ink;''', "p p")
    add("jh12", "double-write-collision", "x y", '''Box a = new Box();
Box b = new Box();
Box w = x ? a : b;
w.mark = "r";
if (y) { b.mark = "g"; }
String tone = a.mark + b.mark;''', "pr rp pg rg")
    add("jh13", "fresh-owner-loses-write", "x", '''Box a = new Box();
a.ink = "a";
if (x) { a = new Box(); }
String tone = a.ink;''', None)
    add("jh14", "foreign-owner", "x", '''Box a = Palette.box(x);
String tone = a.mark;''', None)
    add("jh15", "partial-write-via-selection", "x", '''Box a = new Box();
Box b = new Box();
Box w = x ? a : b;
w.ink = "g";
String tone = b.ink;''', None)

    add("gc01", "ignore-flag", "x", '''tone := dab(x, "r")''', "r r",
        'func dab(flag bool, ink string) string { return ink }')
    add("gc02", "negated-predicate", "x", '''tone := "r"
if flip(x) { tone = "b" }''', "b r",
        'func flip(a bool) bool { return !a }')
    add("gc03", "predicate-reflexivity", "x", '''tone := "s"
if both(x, !x) { tone = "b" }''', "s s",
        'func both(a bool, b bool) bool { return a && b }')
    add("gc04", "reverse-arguments", "x", '''ink := "a"
if x { ink = "b" }
tone := stack(ink, "c")''', "ca cb",
        'func stack(a string, b string) string { return b + a }')
    add("gc05", "unused-changing-argument", "x", '''ink := "a"
if x { ink = "b" }
tone := second(ink, "黄")''', "黄 黄",
        'func second(a string, b string) string { return b }')
    add("gc06", "two-stage-frame", "x y", '''ink := "r"
if x { ink = "s" }
if y { ink = frame(ink) }
tone := frame(ink)''', "LrR LsR LLrRR LLsRR",
        'func frame(a string) string { return "L" + a + "R" }')
    add("gc07", "predicate-exit", "x y", '''if either(x, y) { return "skip" }
tone := "p"''', "p - - -",
        'func either(a bool, b bool) bool { return a || b }')
    add("gc08", "argument-permutation-logic", "x y", '''var tone string = "a"
if cut(y, x) { tone = "b" }''', "a a b a",
        'func cut(a bool, b bool) bool { return a && !b }')
    add("gc09", "split-prefix", "x", '''var tone string
if x { tone = cap("b") } else { tone = "ab" }''', "ab ab",
        'func cap(s string) string { return "a" + s }')
    add("gc10", "nested-repetition", "x", '''ink := "z"
if x { ink = "a" }
tone := twice(twice(ink))''', "zzzz aaaa",
        'func twice(s string) string { return s + s }')
    add("gc11", "overwritten-call", "x", '''tone := "a"
if x { tone = tint("b") }
tone = tint("c")''', "cp cp",
        'func tint(s string) string { return s + "p" }')
    add("gc12", "joined-predicate-text", "x y", '''tone := "r"
if both(x, y) { tone = fade(tone) }''', "r r r rf",
        'func both(a bool, b bool) bool { return a && b }\nfunc fade(s string) string { return s + "f" }')
    add("gc13", "direct-text-cycle", "x", '''tone := loop("r")''', None,
        'func loop(s string) string { return loop(s) }')
    add("gc14", "unknown-branch-call", "x", '''tone := "r"
if x { tone = missing(tone) }''', None,
        'func pale(s string) string { return s + "p" }')
    add("gc15", "function-value-call", "x", '''f := tint
tone := f("b")''', None,
        'func tint(s string) string { return s + "z" }')

    add("gh01", "predicate-composition-tautology", "x y", '''tone := "r"
if covered(x, y) { tone = "g" }''', "g g g g",
        'func flip(a bool) bool { return !a }\nfunc covered(a bool, b bool) bool { return a || flip(a) || b }')
    add("gh02", "sibling-call-contexts", "x", '''ink := "b"
if x { ink = "a" }
tone := dot(ink) + dot("c")''', "bpcp apcp",
        'func dot(s string) string { return s + "p" }')
    add("gh03", "snapshot-call-argument", "x", '''ink := "a"
tone := seal(ink)
if x { ink = "b" }''', "aa aa",
        'func seal(s string) string { return s + s }')
    add("gh04", "predicate-gates-exit-and-update", "x y z", '''if cut(x, y) { return "stop" }
tone := "p"
if cut(z, x) { tone = "q" }''', "p - p p q - q p",
        'func cut(a bool, b bool) bool { return a && !b }')
    add("gh05", "mixed-forwarding-chain", "x", '''tone := outer("a", x, "b")''', "ba ba",
        'func inner(k bool, a string, b string) string { return a + b }\nfunc outer(a string, k bool, b string) string { return inner(!k, b, a) }')
    add("gh06", "boolean-local-reassignment", "x y", '''active := on(x, y)
if y { active = !active }
tone := "r"
if active { tone = "k" }''', "r k r r",
        'func on(a bool, b bool) bool { return a || b }')
    add("gh07", "conditional-inverse-order", "x", '''a := "p"
b := "q"
if x { a = "q"; b = "p" }
tone := mix(a, b)
if x { tone = mix(b, a) }''', "pq pq",
        'func mix(a string, b string) string { return a + b }')
    add("gh08", "nested-predicate-arguments", "x y z", '''tone := "a"
if all(any(x, y), z) { tone = "b" }''', "a a a a a b b b",
        'func any(a bool, b bool) bool { return a || b }\nfunc all(a bool, b bool) bool { return a && b }')
    add("gh09", "branch-equal-by-helper-expansion", "x", '''tone := pair("a")
if x { tone = edges("a") }''', "aa aa",
        'func pair(s string) string { return s + s }\nfunc edges(s string) string { return "a" + s }')
    add("gh10", "concatenate-call-results-in-helper", "x", '''ink := "a"
if x { ink = "b" }
tone := border(ink)''', "apcp bpcp",
        'func dot(s string) string { return s + "p" }\nfunc border(s string) string { return dot(s) + dot("c") }')
    add("gh11", "guard-removes-double-stamp", "x y", '''tone := "p"
if x { tone = stamp(tone) }
if y { tone = stamp(tone) }
if (x && y) || (!x && !y) { return "skip" }''', "- ps ps -",
        'func stamp(s string) string { return s + "s" }')
    add("gh12", "conditional-call-chain-depth", "x y", '''tone := "a"
if x { tone = shade(tone) } else { tone = light(tone) }
if y { tone = light(tone) }''', "al als all alsl",
        'func light(s string) string { return s + "l" }\nfunc shade(s string) string { return light(s) + "s" }')
    add("gh13", "mutual-boolean-cycle", "x", '''tone := "p"
if left(x) { tone = "q" }''', None,
        'func left(a bool) bool { return right(a) }\nfunc right(a bool) bool { return left(a) }')
    add("gh14", "unresolved-nested-call", "x", '''tone := glaze("p")''', None,
        'func glaze(s string) string { return missing(s) + "z" }')
    add("gh15", "indirect-condition", "x", '''pred := flip
tone := "b"
if pred(x) { tone = "g" }''', None,
        'func flip(a bool) bool { return !a }')
    return sorted(rows, key=lambda item: item["id"])


def registration():
    def digest(value):
        data = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256((data + "\n").encode("utf-8")).hexdigest()

    rows = cases()
    return {
        "cases": digest(rows),
        "inputs": digest([{k: v for k, v in row.items() if k not in ("expected", "outputs")}
                          for row in rows]),
        "labels": digest([{k: row[k] for k in ("id", "expected", "outputs")} for row in rows]),
    }
