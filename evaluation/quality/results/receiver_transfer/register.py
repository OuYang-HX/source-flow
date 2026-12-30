"""Independent hand registration of miniature drawing formulas. No Java execution."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

CAT = re.compile(r"⟦([\w-]+):|⟧")
MAIN = "paper/Sketch.java"
ROWS = []


def mark(tag, body):
    return "⟦" + tag + ":" + body + "⟧"


def locate(files):
    positions, sources = {}, {}
    for file, template in files.items():
        template = "// 纸张 · 图形轮廓\n" + template + "\n"
        raw = bytearray()
        stack = []
        end = 0
        for match in CAT.finditer(template):
            raw.extend(template[end:match.start()].encode())
            if match[1]:
                stack.append((match[1], len(raw), 1 + raw.count(b"\n")))
            else:
                tag, start, line = stack.pop()
                assert tag not in positions and start < len(raw)
                positions[tag] = dict(file=file, line=line, byteOffset=dict(start=start, end=len(raw)))
            end = match.end()
        raw.extend(template[end:].encode())
        assert not stack and ("⟦".encode() not in raw and "⟧".encode() not in raw)
        sources[file] = raw.decode()
    return positions, sources


def method(key, result, mods="public static", params="int n", name="span"):
    header = mods + " int " + name + "(" + params + ")"
    return mark("m-" + key, header + " { return " + mark("r-" + key, result) + "; }")


def owner(key, name, methods, decl="public final class", tail="", package="paper"):
    return {package + "/" + name + ".java": "package " + package + ";\n" + decl + " "
            + mark("t-" + key, name) + tail + " {\n  " + methods + "\n}"}


def group(*sets):
    out = {}
    for files in sets:
        assert not files.keys() & out.keys()
        out.update(files)
    return out


def name(tag="bind", text="Border"):
    return mark(tag, text)


def site(qualifier="Border", args="3", i=0, method_name="span"):
    return mark("pick" + str(i), mark("read" + str(i), qualifier) + "." + method_name + "(" + args + ")")


def routine(expr, params="", local="", static=True, label="layout"):
    return (" public " + ("static " if static else "") + "int " + label + "(" + params + ") {\n    "
            + local + "return " + expr + ";\n  }")


def known(target, value, binding, *, policy="direct", scope="layout"):
    assert policy in {"direct", "extended"}
    return dict(target=target, value=value, binder=binding, policy=policy, scope=scope)


def refuse(policy, binding=None, scope="layout"):
    assert policy in {"open", "missing", "ill-formed", "no-normal"}
    return dict(target=None, value=None, binder=binding, policy=policy, scope=scope)


def register(family, variant, helpers, caller, labels, *, fields="", imports="", packed=False):
    files = dict(helpers)
    main = "package paper;\n" + imports + "public final class Sketch {\n" + fields + caller + "\n}"
    if packed:
        for key in list(files):
            assert key.startswith("paper/")
            other = files.pop(key).split("\n", 1)[1]
            main += "\n" + other.removeprefix("public ")
    files[MAIN] = main
    ps, sources = locate(files)
    queries = []
    for i, item in enumerate(labels):
        x = item["target"]
        pos = item["binder"]
        queries.append(dict(id=f"R{len(ROWS)+1:03}.{i+1}", selection=ps[f"pick{i}"], receiver=ps[f"read{i}"],
                            binder=ps[pos] if pos else None, declaration=ps["m-" + x] if x else None,
                            result=ps["r-" + x] if x else None, value=item["value"],
                            policy=item["policy"], scope=["Sketch", item["scope"]]))
    ROWS.append(dict(family=family, variant=variant, files=sources, queries=queries))


def decoy():
    return owner("b", "Border", method("b", "n + 2"))


def cases():
    # A type name and a visible value share one spelling. None of these
    # calls mutates the object. For an instance the label is conditional
    # on normal evaluation, never a statement that a null input will return.
    for variant, modifier, decl in (
        ("via-static", "public static", "public final class"),
        ("closed-instance", "public", "public final class"),
        ("fixed-method", "public final", "public class"),
    ):
        helpers = group(decoy(), owner("a", "Ribbon", method("a", "n + 10", modifier), decl))
        ra = known("a", 13, "bind")
        rb = known("b", 5, "t-b")
        field = "  private static final Ribbon " + name() + " = new Ribbon();\n"
        current = "  private final Ribbon " + name() + " = new Ribbon();\n"
        for flag, args, pre, members, expected in (
            ("type", "", "", "", rb),
            ("parameter", "Ribbon " + name(), "", "", ra),
            ("local", "", "Ribbon " + name() + " = new Ribbon(); ", "", ra),
            ("copy", "Ribbon sheet", "final Ribbon " + name() + " = sheet; ", "", ra),
            ("var", "", "var " + name() + " = new Ribbon(); ", "", ra),
            ("deferred", "", "Ribbon " + name() + "; Border = new Ribbon(); ", "", ra),
            ("reassigned", "Ribbon " + name(), "Border = new Ribbon(); ", "", ra),
            ("field", "", "", field, ra),
            ("field-same", "Ribbon " + name(), "", "  private static final Border Border = new Border();\n", ra),
            ("field-over-local", "", "final Ribbon " + name() + " = new Ribbon(); ",
             "  private static final Border Border = new Border();\n", ra),
            ("expired", "", "{ Ribbon Border = new Ribbon(); }\n    ", "", rb),
            ("sibling", "", "", "  static int other(Ribbon Border) {return 0;}\n", rb),
            ("null", "", "Ribbon " + name() + " = null; ", "",
             ra if variant == "via-static" else refuse("no-normal", "bind")),
        ):
            register(variant, flag, helpers, routine(site(), args, pre), [expected], fields=members)
        register(variant, "instance-field", helpers, routine(site(), static=False), [ra], fields=current)
        register(variant, "late-field", helpers, routine(site()) + "\n" + field, [ra])
        register(variant, "qualified-field", helpers, routine(site("this.Border"), static=False),
                 [known("a", 13, "bind", policy="extended")], fields=current)
        register(variant, "parenthesized", helpers, routine(site("(Border)"), "Ribbon " + name()),
                 [known("a", 13, "bind", policy="extended")])
        register(variant, "packed", helpers, routine(site(), "Ribbon " + name()), [ra], packed=True)
        register(variant, "ordinary-name", helpers, routine(site("fold"), "Ribbon " + name(text="fold")), [ra])
        register(variant, "fresh", helpers, routine(site("new Ribbon()")), [known("a", 13, "t-a")])
        register(variant, "fresh-local", helpers,
                 routine(site("fold"), local="Ribbon " + name(text="fold") + " = new Ribbon(); "), [ra])
        register(variant, "alias", helpers,
                 routine(site("other"), "Ribbon Border", "Ribbon " + name(text="other") + " = Border; "), [ra])

        # Keep the call spelling fixed across several disjoint scopes in one declaration.
        local = ("int seed = " + site(i=0) + ";\n    "
                 + "{ Ribbon " + name("inside") + " = new Ribbon(); int left = " + site(i=1) + "; }\n    "
                 + "int edge = " + site(i=2) + ";\n    Ribbon " + name("last") + " = new Ribbon(); ")
        register(variant, "scope-transitions", helpers, routine(site(i=3), local=local),
                 [rb, known("a", 13, "inside"), rb, known("a", 13, "last")])
        register(variant, "method-neighbors", helpers,
                 routine(site(i=0), "Ribbon " + name()) + "\n" + routine(site(i=1), label="margin"),
                 [ra, known("b", 5, "t-b", scope="margin")])
        register(variant, "field-then-local", helpers,
                 routine(site(i=1), local="int w = " + site(i=0) + "; Ribbon " + name() + " = new Ribbon(); "),
                 [known("b", 5, "prior"), ra],
                 fields="  static final Border " + name("prior") + " = new Border();\n")

    for kind, mod in (("static", "public static"), ("instance", "public")):
        equal = group(decoy(), owner("a", "Ribbon", method("a", "2 + n", mod)))
        register("coincident", kind, equal, routine(site(i=1), local="int w = " + site(i=0)
                 + "; Ribbon " + name() + " = new Ribbon(); "), [known("b", 5, "t-b"), known("a", 5, "bind")])

        # A selected body is identified by its owner, declaration and return site,
        # including when competing bodies happen to have identical output.
        variants = [
            ("promote", ("short","int","long"), "(byte)1", 0),
            ("shift", ("byte","int","float"), "(byte)1 << 2L", 1),
            ("char", ("short","long","float"), "'A'", 1),
            ("boolean", ("boolean","int"), "3 < 4", 0),
            ("conditional", ("byte","int","long"), "true ? (byte)2 : 4", 0),
            ("narrowing", ("byte","int","long"), "false ? (byte)2 : 128", 1),
            ("widen", ("long","float","double"), "1", 0),
            ("float", ("int","float","double"), "2L", 1),
            ("boolean-choice", ("boolean","int"), "false ? true : false", 0),
            ("exact-double", ("float","double"), "0.25d", 1),
        ]
        for case, signs, expr, chosen in variants:
            deck = "\n  ".join(method(f"a{j}", str(21 + j), mod, typ + " n") for j, typ in enumerate(signs))
            helpers = group(decoy(), owner("a", "Ribbon", deck))
            register("selection-" + kind, case, helpers, routine(site(args=expr), "Ribbon " + name()),
                     [known("a"+str(chosen), 21 + chosen, "bind")])
        deck = method("a", "n + 4", mod) + "\n  " + method("z", "7", mod, "long n")
        register("selection-" + kind, "equal-value-different-overloads", group(decoy(), owner("a", "Ribbon", deck)),
                 routine(site(i=1, args="3L"), "Ribbon " + name(), "int left = " + site(i=0) + "; "),
                 [known("a", 7, "bind"), known("z", 7, "bind")])

    # Type aliases across packages and explicit imports.
    left = owner("l", "Trim", method("l", "11"), package="lines")
    right = owner("r", "Trim", method("r", "17"), package="fills")
    full = group(left, right)
    for label, select, imp, decision in [
        ("single", "Trim", "import lines.Trim;\n", known("l",11,"t-l")),
        ("reversed", "Trim", "import fills.Trim;\n", known("r",17,"t-r")),
        ("single-wild", "Trim", "import lines.*;\nimport fills.Trim;\n", known("r",17,"t-r",policy="extended")),
        ("qualified", "fills.Trim", "import lines.Trim;\n", known("r",17,"t-r",policy="extended")),
        ("ambiguous", "Trim", "import lines.*;\nimport fills.*;\n", refuse("ill-formed")),
        ("duplicate-single", "Trim", "import lines.Trim;\nimport fills.Trim;\n", refuse("ill-formed")),
        ("not-imported", "Trim", "", refuse("ill-formed")),
    ]:
        register("packages", label, full, routine(site(select)), [decision], imports=imp)
    register("packages", "two-import-and-param", full,
             routine(site("Trim"), "fills.Trim " + name(text="Trim")), [known("r",17,"bind")],
             imports="import lines.Trim;\n")
    register("packages", "qualified-param-shadow", full,
             routine(site("Trim"), "lines.Trim " + name(text="Trim")), [known("l",11,"bind")],
             imports="import fills.Trim;\n")
    register("packages", "qualified-local", full, routine(site("Trim"),
             local="var " + name(text="Trim") + " = new fills.Trim(); "), [known("r",17,"bind")],
             imports="import lines.Trim;\n")
    register("packages", "unrelated-package", group(full, owner("p", "Trim", method("p", "23"))),
             routine(site("Trim")), [known("p",23,"t-p")])
    register("packages", "explicit-wins", group(full, owner("p", "Trim", method("p", "23"))),
             routine(site("Trim")), [known("l",11,"t-l")], imports="import lines.Trim;\n")
    for label, mod in (("package-access","static"), ("protected", "protected static"),
                       ("private", "private static"), ("public", "public static")):
        helper = owner("l", "Trim", method("l", "11", mod), package="lines")
        label_info = known("l",11,"t-l") if label=="public" else refuse("ill-formed","t-l")
        register("visibility", label, helper, routine(site("Trim")), [label_info], imports="import lines.Trim;\n")

    def family(parent_mod, child_mod=None):
        base = owner("x", "Glyph", method("x", "n + 6", parent_mod), "public class")
        derived = owner("y", "Round", method("y", "n + 9", child_mod) if child_mod else "",
                        tail=" extends Glyph")
        return group(decoy(), base, derived)
    fixed = known("x", 9, "bind", policy="extended")
    sub = known("y", 12, "bind", policy="extended")
    glyph = "Glyph " + name()
    disk = "Round " + name()
    for mode, helpers, base_label, sub_label, constructed in [
        ("static-hide", family("public static", "public static"), fixed, sub, fixed),
        ("static-inherit", family("public static"), fixed, fixed, fixed),
        ("final-inherit", family("public final"), fixed, fixed, fixed),
        ("override", family("public","public"), refuse("open","bind"), sub, sub),
        ("inheritable", family("public"), refuse("open","bind"), fixed, fixed),
    ]:
        register("hierarchy", mode+"-base", helpers, routine(site(), glyph), [base_label])
        register("hierarchy", mode+"-sub", helpers, routine(site(), disk), [sub_label])
        register("hierarchy", mode+"-initialized", helpers,
                 routine(site(),local=glyph+" = new Round(); "), [constructed])
    opened = family("public","public")
    register("dynamic", "base-new", opened, routine(site(), local=glyph+" = new Glyph(); "), [fixed])
    register("dynamic", "base-then-sub", opened, routine(site(), local=glyph+" = new Glyph(); Border = new Round(); "), [sub])
    register("dynamic", "via-alias", opened, routine(site(), "Glyph source", glyph + " = source; "), [refuse("open","bind")])
    register("dynamic", "object-choice", opened, routine(site(), "boolean b",
             glyph + " = b ? new Glyph() : new Round(); "), [refuse("open","bind")])
    register("dynamic", "no-visible-override", group(decoy(),owner("x","Glyph",method("x","9","public"),"public class")),
             routine(site(), glyph), [refuse("open","bind")])
    register("dynamic", "mutable-field", opened, routine(site()), [refuse("open","bind")],
             fields="  public static Glyph " + name() + " = new Glyph();\n")
    register("dynamic", "abstract-method",
             group(decoy(),owner("x","Glyph","public abstract int span(int n);", "public abstract class")),
             routine(site(), glyph), [refuse("open","bind")])
    register("dynamic", "default-method",
             group(decoy(),owner("x","Glyph",method("x","9","default"), "public interface")),
             routine(site(), glyph), [refuse("open","bind")])
    register("dynamic", "fixed-local-type", group(decoy(),owner("x","Glyph",method("x","9","public"),"public class")),
             routine(site(),local=glyph + " = new Glyph(); "), [fixed])
    for tag, text, decision in (
        ("missing-type", routine(site(), "Ribbon " + name()), refuse("missing","bind")),
        ("missing-local-type", routine(site(), local="Ribbon " + name() + " = null; "), refuse("missing","bind")),
        ("missing-parameter-of-method", routine(site(), "Ribbon " + name()), refuse("missing","bind")),
        ("missing-qualifier", routine(site("Shape")), refuse("missing")),
        ("missing-argument", routine(site(args="offset()")), refuse("missing","t-b")),
    ):
        helpers=decoy()
        if tag=="missing-parameter-of-method":
            helpers=group(helpers, owner("a","Ribbon",method("a","2",params="Absent n")))
        register("incomplete", tag, helpers, text, [decision])
    register("incomplete", "missing-import", {}, routine(site()), [refuse("missing")], imports="import lines.Border;\n")
    register("incomplete", "missing-source", decoy(), routine(site()), [refuse("missing","bind")],
             fields="  static final Ribbon " + name() + " = null;\n")
    for tag, member in (
        ("nonexistent", method("a", "4", name="weight")),
        ("private", method("a", "4", mods="private static")),
        ("non-applicable", method("a", "4", params="byte n")),
        ("wrong-arity", method("a", "4", params="int n, int m")),
        ("duplicated", method("a","4") + "\n  " + method("b1","7")),
        ("malformed", "public static int span( n) {return 4;}"),
        ("invalid-body", "public static int span(int n) {return ;}"),
        ("missing-body", "public static int span(int n);"),
    ):
        register("bad-declarations", tag, group(decoy(), owner("a","Ribbon",member)),
                 routine(site(), "Ribbon " + name()), [refuse("ill-formed","bind")])
    for tag, args, pre in (
        ("primitive", "int " + name(), ""),
        ("no-assignment", "", "Ribbon " + name() + "; "),
        ("local-duplicate", "", "Ribbon " + name() + " = null; Ribbon Border = null; "),
        ("conflict", "Ribbon " + name(), "Ribbon Border = null; "),
        ("self-read", "", "Ribbon " + name() + " = Border; "),
    ):
        register("bad-receivers", tag, group(decoy(), owner("a","Ribbon",method("a","29"))),
                 routine(site(), args, pre), [refuse("ill-formed","bind")])
    register("bad-receivers", "type-instead-of-instance",
             owner("b", "Border", method("b","5","public")), routine(site()), [refuse("ill-formed","t-b")])
    register("bad-receivers", "interface-static-via-value", group(decoy(),
             owner("a","Ribbon",method("a","29"),"public interface")), routine(site(),"Ribbon "+name()),
             [refuse("ill-formed","bind")])
    register("bad-receivers", "field-without-this", group(decoy(), owner("a","Ribbon",method("a","29"))),
             routine(site()), [refuse("ill-formed","bind")], fields="  private final Ribbon " + name() + " = null;\n")
    # Valid shapes whose argument conversion or method shape exceeds a simple primitive resolver.
    for tag, member, args in (
        ("generic", mark("m-a", "public static <T> int span(T x) { return "+mark("r-a","32")+"; }"), "3"),
        ("boxed", method("a", "32", params="Integer x"), "3"),
        ("variadic", method("a", "32", params="int... n"), "3, 4"),
        ("array", method("a", "32", params="int[] n"), "new int[] {3}"),
        ("literal", method("a", "32", params="String n"), '"page"'),
    ):
        register("extra-shape", tag, group(decoy(),owner("a","Ribbon",member)),
                 routine(site(args=args),"Ribbon "+name()), [known("a",32,"bind",policy="extended")])
    return ROWS


if __name__ == "__main__":
    data = cases()
    assert len({(r["family"], r["variant"]) for r in data}) == len(data)
    assert len({json.dumps(r["files"], sort_keys=True) for r in data}) == len(data)
    raw = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",",":")).encode()
    path = Path("evaluation/quality/receiver_transfer.json")
    with path.open("xb") as out:
        out.write(raw)
    print(sha256(raw).hexdigest(), len(data))
    print(Counter(q["policy"] for r in data for q in r["queries"]))
