"""Hand registration of Java classroom snippets. No parse or execution step."""
from __future__ import annotations

from hashlib import sha256
import json
import re

_MARK = re.compile(r"«([A-Za-z0-9_]+):|»")


def mark(key, text):
    return f"«{key}:{text}»"


def unmark(files):
    loc, out = {}, {}
    for path, content in files.items():
        text = "// 画格与颜色\n" + content + "\n"
        stack, data, prior = [], bytearray(), 0
        for found in _MARK.finditer(text):
            data.extend(text[prior:found.start()].encode())
            if found[1]:
                stack.append((found[1], len(data), data.count(b"\n") + 1))
            else:
                key, left, line = stack.pop()
                assert key not in loc and left < len(data)
                loc[key] = dict(file=path, line=line, byteOffset=dict(start=left, end=len(data)))
            prior = found.end()
        data.extend(text[prior:].encode())
        assert not stack and "«" not in data.decode() and "»" not in data.decode()
        out[path] = data.decode()
    return out, loc


def owner(name, members, tail="", *, package="draft", head="public final class"):
    file = package + "/" + name + ".java"
    return {file: f"package {package};\n{head} {name}{tail} {{\n  {members}\n}}"}


def method(tag, number, params="int n", prefix="public"):
    expr = mark("ret"+tag, str(number))
    return mark("def"+tag, f"{prefix} int cells({params}) {{ return {expr}; }}")


def static(tag, number, params="int n"):
    return method(tag, number, params, "public static")


def measure(receiver, args="6", index=0):
    return mark("call"+str(index), mark("use"+str(index), receiver)+".cells("+args+")")


def known(declaration, *actual):
    return ("finite", declaration, list(actual) or [declaration])


def guard(kind, declaration=None):
    assert kind in ("open", "invalid", "incomplete")
    return (kind, declaration, [])


def cases():
    rows = []

    def put(family, name, others, body, *answers, params="", fields="", imports="", parent=""):
        main = owner("Board", fields+"\n  public int paint("+params+") {\n    "+body+"\n  }", parent)
        main = {k: v.replace("package draft;\n", "package draft;\n"+imports) for k, v in main.items()}
        files, pos = unmark(others | main)
        tasks = []
        for i, (kind, declaration, actual) in enumerate(answers):
            targets = []
            for label in actual:
                loc = pos["ret"+label]
                left, right = loc["byteOffset"]["start"], loc["byteOffset"]["end"]
                # Only explicitly labelled decimal return literals are used.
                raw = files[loc["file"]].encode()[left:right]
                assert raw.isdigit()
                targets.append(dict(value=int(raw), method=pos["def"+label], result=loc))
            tasks.append(dict(id=f"Q{len(rows)+1:03}.{i+1}", policy=kind, selection=pos["call"+str(i)],
                              receiver=pos["use"+str(i)], declaration=pos.get("def"+declaration) if declaration else None,
                              values=sorted({t["value"] for t in targets}), targets=targets))
            if declaration:
                assert tasks[-1]["declaration"]
        rows.append(dict(family=family, name=name, files=files, queries=tasks))

    # The visible type in the caller competes with a field or a flow-scoped variable.
    tile = owner("Tile", static("tile", 91))
    color = owner("Paint", method("paint", 7))
    thick = owner("Thick", method("thick", 19))
    common = tile | color | thick
    use = measure("Tile")
    again = measure("Tile", index=1)
    last = measure("Tile", index=2)
    one = "return "+use+";"
    p, t, h = known("paint"), known("tile"), known("thick")
    field = "private final Paint Tile = new Paint();"
    brand = owner("Canvas", "public final Paint Tile = new Paint();", head="public class")
    shared = common | brand
    put("fields", "inherited", shared, one, p, parent=" extends Canvas")
    put("fields", "qualified-and-parameter", shared, "int a = "+use+"; return "+measure("this.Tile", index=1)+";",
        h, p, parent=" extends Canvas", params="Thick Tile")
    put("fields", "super-and-hidden", shared, "int a = "+use+"; return "+measure("super.Tile", index=1)+";",
        h, p, parent=" extends Canvas", fields="private final Thick Tile = new Thick();")
    put("fields", "block-between-uses", shared,
        "int a = "+use+"; { Thick Tile = new Thick(); int b = "+again+"; } return "+last+";",
        p, h, p, parent=" extends Canvas")
    put("fields", "enclosing-type", common, "int a = "+use+"; return "+measure("draft.Tile", index=1)+";",
        p, t, fields=field)
    put("fields", "local-primary", common, "Paint Tile = new Paint(); return "+measure("this.Tile")+";",
        h, fields="private final Thick Tile = new Thick();")
    put("fields", "overlapping-declarators", common, "Paint alias = Tile, Tile = new Paint(); return "+use+";",
        p, fields="private final Paint Tile = new Paint();")
    # Fields are selected by the declared type, even when the object has a hidden field.
    boxes = shared | owner("Palette", "public final Thick Tile = new Thick();", " extends Canvas")
    put("fields", "field-selection", boxes,
        "Canvas kit = new Palette(); int a = "+measure("kit.Tile")+"; return "+
        measure("((Palette) kit).Tile", index=1)+";", p, h)
    put("fields", "inherited-static", common | owner("Canvas", "public static final Paint Tile = new Paint();",
        head="public class"), one, p, parent=" extends Canvas")

    put("patterns", "condition", common, "return obj instanceof Paint Tile ? "+use+" : "+again+";",
        p, t, params="Object obj")
    put("patterns", "negated-exit", common,
        "if (!(obj instanceof Paint Tile)) return "+use+"; return "+again+";", t, p, params="Object obj")
    put("patterns", "positive-exit", common,
        "if (obj instanceof Thick Tile) return "+use+"; return "+again+";", h, p, params="Object obj", fields=field)
    put("patterns", "short-circuit", common,
        "if (obj instanceof Paint Tile && "+use+" > 10) return 1; return "+again+";", p, t, params="Object obj")
    put("patterns", "loop-and-after", common, "for (Paint Tile : parts) { return "+use+"; } return "+again+";",
        p, t, params="Paint[] parts")
    put("patterns", "for-initializer", common,
        "for (Thick Tile = new Thick(); show; ) { return "+use+"; } return "+again+";", h, p,
        params="boolean show", fields=field)
    put("patterns", "local-type", common, "int a = "+use+"; class Tile { "+static("here", 51)+
        " } return "+again+";", t, known("here"))
    put("patterns", "member-type", common, one, known("member"),
        fields="static final class Tile { "+static("member", 63)+" }")

    # A package-like token can be a variable. Static fields and types may share a simple spelling.
    ink = owner("Tile", static("ink", 28), package="ink")
    tray = owner("Tray", "public final Paint Tile = new Paint();")
    prefix = ink | common | tray
    segment = "return "+measure("ink.Tile")+";"
    put("prefix", "field", prefix, segment, p, fields="private final Tray ink = new Tray();")
    put("prefix", "parameter", prefix, segment, p, params="Tray ink")
    put("prefix", "local", prefix, "Tray ink = new Tray(); "+segment, p)
    put("prefix", "block-ended", prefix, "{ Tray ink = new Tray(); } "+segment, known("ink"))
    put("prefix", "type-first", prefix | owner("ink", "public static final Thick Tile = new Thick();"),
        segment, h)
    put("prefix", "shadow-on-second-use", prefix,
        "int a = "+measure("ink.Tile")+"; Tray ink = new Tray(); return "+measure("ink.Tile", index=1)+";",
        known("ink"), p)
    # Marked imports only introduce fields. No nested types of these names exist here.
    rack = owner("Rack", "public static final Paint Tile = new Paint();")
    roll = owner("Roll", "public static final Thick Tile = new Thick();")
    shelves = common | ink | rack | roll
    single = "import static draft.Rack.Tile;\n"
    crowd = "import static draft.Roll.*;\n"
    both = crowd+"import static draft.Rack.*;\n"
    typed = "import ink.Tile;\n"
    put("imports", "imported-field", shelves, one, p, imports=single)
    put("imports", "imported-field-and-type", shelves, one, p, imports=single+typed)
    put("imports", "field-over-star", shelves, one, p, imports=crowd+single)
    put("imports", "declared-field-over-import", shelves, one, h,
        imports=single+typed, fields="private final Thick Tile = new Thick();")
    put("imports", "two-field-stars-with-local", shelves, one, p, params="Paint Tile", imports=both)
    put("imports", "two-field-stars", shelves, one, guard("invalid"), imports=both)
    put("imports", "imported-field-type-distinct", shelves,
        "int a = "+use+"; return "+measure("ink.Tile", index=1)+";", h, known("ink"), imports=crowd+typed)
    put("imports", "inherited-star", shelves | owner("Canvas", "public final Paint Tile = new Paint();",
        head="public class"), one, p, imports=crowd, parent=" extends Canvas")
    put("imports", "same-type-via-two-stars", common | owner("Tick", static("tick", 42), package="ink") |
        owner("Tick", static("neighbor", 16)), "return "+measure("Tick")+";", known("neighbor"),
        imports="import ink.*;\nimport draft.*;\n")
    put("imports", "specific-nested-type", shelves | owner("Kit", "public static final class Tile { "+
        static("subclass", 3)+" }"), one, known("subclass"), imports="import static draft.Kit.Tile;\nimport ink.*;\n")
    put("imports", "competing-type-stars-bound", color | ink | owner("Tile", static("blue", 55), package="tone"),
        one, p, params="Paint Tile", imports="import ink.*;\nimport tone.*;\n")
    put("imports", "competing-type-stars-unbound", color | ink | owner("Tile", static("blue", 55), package="tone"),
        one, guard("invalid"), imports="import ink.*;\nimport tone.*;\n")

    # A finite set of values can require several different return locations.
    plain = owner("Shape", method("shape", 10), head="public class")
    family = (tile | plain | owner("Fine", method("fine", 14), " extends Shape") |
              owner("Coarse", method("coarse", 22), " extends Shape") |
              owner("Pale", method("pale", 14), " extends Shape"))
    f, c = known("shape", "fine"), known("shape", "coarse")
    fc = known("shape", "fine", "coarse")
    start = "Shape Tile = new Fine(); "
    change = "if (b) Tile = new Coarse(); "
    for label, body, answers in (
        ("exclusive", start+change+one, [fc]),
        ("side-exit", start+change+"if (b) return 0; "+one, [f]),
        ("not-side-exit", start+change+"if (!b) return 0; "+one, [c]),
        ("only-non-null", start+"if (b) Tile = null; else Tile = new Coarse(); "+one, [c]),
        ("equal-outcomes", start+"if (b) Tile = new Pale(); "+one, [known("shape","fine","pale")]),
        ("repeated-test", start+change+"if (b) Tile = new Fine(); "+one, [f]),
        ("complement", start+change+"if (!b) Tile = new Coarse(); "+one, [c]),
        ("rebound", start+change+"b = !b; if (b) Tile = new Coarse(); "+one, [c]),
        ("saved-alias", start+"Shape saved = Tile; "+change+"return "+measure("saved")+";", [f]),
        ("shared-alias", start+change+"Shape saved = Tile; Tile = new Shape(); return "+measure("saved")+";", [fc]),
        ("post-join", start+change+"Tile = new Shape(); "+one, [known("shape")]),
        ("deferred", "Shape Tile; if (b) Tile = new Coarse(); else Tile = new Fine(); "+one, [fc]),
        ("both-sides", start+"if (b) { Tile = new Coarse(); return "+use+"; } return "+again+";", [c, f]),
        ("two-uses", start+"int a = "+use+"; "+change+"return "+again+";", [f, fc]),
        ("conditional", "Shape Tile = b ? new Fine() : new Coarse(); "+one, [fc]),
        ("cast", start+change+"return "+measure("((Fine) Tile)")+";", [known("fine")]),
    ):
        put("join", label, family, body, *answers, params="boolean b")
    put("join", "ordinary-switch", family,
        "Shape Tile = new Shape(); switch (n) { case 1: Tile = new Fine(); break; "+
        "case 4: Tile = new Coarse(); break; default: Tile = null; } "+one, fc, params="int n")
    put("join", "unrelated-guards", family,
        start+change+"if (x) Tile = new Shape(); "+one, known("shape","fine","coarse"), params="boolean b, boolean x")
    put("join", "input-eliminated", family,
        "if (b) Tile = new Fine(); else Tile = new Coarse(); "+one, fc, params="Shape Tile, boolean b")
    put("join", "single-pass", family, start+"do { Tile = new Coarse(); } while (false); "+one, c)

    # Compile-time lookup, overload resolution and run-time selection are separate.
    lines = tile | owner("Line", "\n  ".join((static("si",31), static("ss",35,"short n"),
        static("sd",39,"double n"))), head="public class") | owner("Arc", "\n  ".join((
        static("al",41,"long n"), static("ab",42,"byte n"), static("ad",49,"double n"))), " extends Line")
    for label, receiver, args, prologue, result in (
        ("exact-inherited", "Arc", "6", "", "si"),
        ("inherited-short", "Arc", "(short)6", "", "ss"),
        ("hidden-through-parent", "Tile", "5.0", "Line Tile = new Arc(); ", "sd"),
        ("hidden-through-child", "Tile", "5.0", "Arc Tile = new Arc(); ", "ad"),
        ("cast-to-parent", "((Line) new Arc())", "(byte)7", "", "ss"),
        ("derived-byte", "Tile", "(byte)1", "var Tile = new Arc(); ", "ab"),
        ("parent-byte", "Tile", "(byte)1", "Line Tile = new Arc(); ", "ss"),
        ("wider-literal", "Tile", "2L", "Line Tile = new Arc(); ", "sd"),
        ("shift", "Tile", "(short)6 >> 2L", "Arc Tile = new Arc(); ", "si"),
        ("unboxing", "Tile", "v", "Arc Tile = new Arc(); ", "si"),
        ("null-static", "Tile", "8L", "Arc Tile = null; ", "al"),
        ("branch-static-type", "Tile", "8L", "Line Tile = new Arc(); if (flag) Tile = new Line(); ", "sd"),
    ):
        params = {"unboxing":"Integer v","branch-static-type":"boolean flag"}.get(label, "")
        put("static", label, lines, prologue+"return "+measure(receiver,args)+";", known(result), params=params)
    put("static", "cast-and-inferred-pair", lines, "Arc a = new Arc(); Line b = a; int k = "+
        measure("a","4L")+"; return "+measure("b","4L",1)+";", known("al"), known("sd"))
    ambiguous = tile | owner("Line", static("left",30,"int n, long m"), head="public class") | owner(
        "Arc", static("right",32,"long n, int m"), " extends Line")
    for label, args, answer in (("ambiguous","1,2",guard("invalid")), ("pick-parent","1,2L",known("left")),
                                 ("pick-child","1L,2",known("right"))):
        put("static", label, ambiguous, "return "+measure("Tile",args)+";", answer, params="Arc Tile")

    curves = (tile | owner("Path", method("pi",61)+"\n  "+method("pd",69,"double n"), head="public class")
              | owner("Bend", "\n  ".join((method("bi",71), method("bl",75,"long n"), method("bb",79,"byte n"))),
                      " extends Path"))
    for label, receiver, args, prologue, answer in (
        ("cast-parent", "((Path) new Bend())", "(byte)1", "", known("pi","bi")),
        ("cast-inherited", "((Path) new Bend())", "3L", "", known("pd")),
        ("via-parent", "Tile", "(byte)1", "Path Tile = new Bend(); ", known("pi","bi")),
        ("via-child", "Tile", "(byte)1", "Bend Tile = new Bend(); ", known("bb")),
        ("parent-long", "Tile", "5L", "Path Tile = new Bend(); ", known("pd")),
        ("child-long", "Tile", "5L", "Bend Tile = new Bend(); ", known("bl")),
        ("overridden", "Tile", "5", "Path Tile = new Bend(); ", known("pi","bi")),
        ("copied", "Tile", "5", "Path original = new Bend(); Path Tile = original; original = new Path(); ",
          known("pi","bi")),
        ("cast-child", "((Bend) Tile)", "5L", "Path Tile = new Bend(); ", known("bl")),
    ):
        put("virtual", label, curves, prologue+"return "+measure(receiver,args)+";", answer)
    put("virtual", "two-implementations", curves, "Path Tile = new Path(); if (b) Tile = new Bend(); "+one,
        known("pi","pi","bi"), params="boolean b")
    put("virtual", "one-signature", curves, "Path Tile = new Path(); if (b) Tile = new Bend(); return "+
        measure("Tile","3L")+";", known("pd"), params="boolean b")
    put("virtual", "super-bound", curves, "int a = "+measure("super")+"; return "+measure("this",index=1)+";",
        known("pi"), known("own"), fields=method("own", 81), parent=" extends Path")
    put("virtual", "field-retyped", curves, one, known("pi","bi"),
        fields="private final Path Tile = new Bend();")
    put("virtual", "type-test-narrow", curves,
        "if (!(item instanceof Bend Tile)) return 0; return "+measure("Tile","(byte)4")+";",
        known("bb"), params="Path item")

    # Open receivers admit arbitrary int-valued overrides. An incomplete snapshot
    # is different from a provably invalid declaration or ambiguous expression.
    put("unknown", "open-parameter", curves, one, guard("open","pi"), params="Path Tile")
    put("unknown", "open-alternative", curves,
        "Path Tile = b ? new Bend() : source; "+one, guard("open","pi"), params="Path source, boolean b")
    put("unknown", "open-saved", family, "Shape Tile = source; source = new Fine(); "+one,
        guard("open","shape"), params="Shape source")
    put("unknown", "missing-qualified-parent", tile, one, guard("incomplete"), params="Paint Tile",
        imports="import layer.Paint;\n")
    put("unknown", "missing-implementation", tile, one, guard("incomplete"), parent=" extends Absent")
    put("unknown", "missing-static-import", tile, one, guard("incomplete"), imports="import static pack.Tool.Tile;\n")
    put("unknown", "primitive-prefix", prefix, segment, guard("invalid"), params="int ink")
    put("unknown", "inherited-field-collision", common |
        owner("Ink", "Paint Tile = new Paint();", head="public interface") |
        owner("Tone", "Thick Tile = new Thick();", head="public interface"), one,
        guard("invalid"), parent=" implements Ink, Tone")
    put("unknown", "wrong-receiver-kind", common, "return "+measure("Paint")+";", guard("invalid"))

    assert len({(r["family"],r["name"]) for r in rows}) == len(rows)
    assert len({json.dumps(r["files"], sort_keys=True) for r in rows}) == len(rows)
    return rows


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


if __name__ == "__main__":
    rows = cases()
    raw = encode(rows)
    print(len(rows), sum(len(x["queries"]) for x in rows), sha256(raw).hexdigest())
