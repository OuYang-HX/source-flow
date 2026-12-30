"""Only explicit constant declarations in inert Java snapshots are projected."""
import unittest
from unittest.mock import patch

from jstring import Inspector, Request

FACT = "finite_assertions"
BASE = dict(members="declared", loops="structured", integers="java32")


def named(name, text):
    start = text.encode().index(b"class " + name.encode()) + 6
    return dict(file=name + ".java", start=start, end=start + len(name))


GLOBAL = ("package paint; import figures.*; public final class Colors {"
          "private static final int BASE = 2; public static final int N = 2 + BASE;"
          "public static int live = 4; public static final Object holder = new Object();"
          "public static final int D = lookup(); public static int lookup() { int n=4; return n; }"
          "public static final boolean OK = N > 0; }")
PARENTS = ("package paint; public abstract class P extends Q { void mix(){} }",
           "package paint; public class Q { public Q(){} }")


def board(term="Colors.N == 4", provider=GLOBAL, parents=PARENTS, *, inherit=True,
          before="package ink; import paint.*;", preceding=""):
    text = (before + " public class C" + (" extends P" if inherit else "") + " { " + preceding
            + "void draw(boolean b) { assert " + term + "; }}")
    pos = text.index("assert ")
    files = {"C.java": text, "Colors.java": provider}
    sources = []
    for source in parents:
        name = source.split("class ")[1].split()[0]
        files[name + ".java"] = source
        sources.append(named(name, source))
    options = dict(BASE, projection="constants", providers=[named("Colors", provider)], parents=sources)
    return files, ("C.java", pos, text.index(";", pos) + 1, FACT), options


def decide(data):
    files, site, contract = data
    return Inspector(files).decide(Request(*site, contract))


class ProjectedConstantTests(unittest.TestCase):
    def test_inherited_context_and_irrelevant_members(self):
        files, site, options = board("Colors.OK && (b || Colors.N < 0)")
        view = Inspector(files)
        a, b, c = view.decide_many([Request(*site, opt) for opt in
                                    (BASE, options, dict(BASE, providers=options["providers"]))])
        self.assertEqual((a.reason.value, b.reason.value, c.reason.value), ("unsupported", "solved", "unsupported"))
        fact = b.answer["facts"][FACT]
        self.assertEqual(fact["enabled"]["failureRows"], [0])
        self.assertEqual([x["role"] for x in fact["boundClasses"]], ["provider", "parent", "parent"])
        self.assertEqual([x["file"] for x in fact["boundClasses"]], ["Colors.java", "P.java", "Q.java"])
        self.assertEqual(len([i for i in fact["evidence"] if i["file"] == "Colors.java"]), 3)
        fact["boundClasses"][0]["byteOffset"]["start"] = -1
        fresh = view.decide(Request(*site, options))
        self.assertEqual(fresh.answer["facts"][FACT]["boundClasses"][0]["byteOffset"]["start"],
                         options["providers"][0]["start"])

    def test_never_fold_runtime_values_or_methods(self):
        for term in ("Colors.D==4", "Colors.lookup()==4", "Colors.live==4", "Colors.BASE==2",
                     "Colors.holder!=null", "Colors.MISSING==0", "true || Colors.live==4"):
            with self.subTest(term=term):
                reply = decide(board(term))
                self.assertEqual(reply.reason.value, "unsupported")
                self.assertNotIn("boundClasses", reply.answer["facts"][FACT])

    def test_reject_shadowing_missing_ancestors_and_bad_chains(self):
        for data in (board(parents=()), board(parents=PARENTS[:1]), board(parents=PARENTS[::-1]),
                     board(preceding="final int Colors=1;"), board(before="package ink; import shade.*;"),
                     board(before="package ink; import paint.*; import mask.*;"),
                     board(parents=(PARENTS[0], PARENTS[1].replace("public Q", "int Colors; public Q"))),
                     board(provider=GLOBAL.replace("2 + BASE", "1 + live")),
                     board(provider=GLOBAL.replace("2 + BASE", "Colors.N")),
                     board(provider=GLOBAL.replace("final int N", "int N")),
                     board(provider=GLOBAL.replace("final int N", "final long N")),
                     board(provider=GLOBAL.replace("final int N", "final int[] N"))):
            with self.subTest(data=data[0]["Colors.java"][:48]):
                self.assertEqual(decide(data).reason.value, "unsupported")

    def test_one_or_no_import_and_no_parents(self):
        for prefix in ("package paint;", "package ink; import paint.Colors;"):
            self.assertEqual(decide(board(inherit=False, parents=(), before=prefix)).reason.value, "solved")

    def test_contract_is_closed_and_no_exception_swallowing(self):
        files, site, opts = board()
        for choice in (dict(opts, projection="all"), dict(opts, parents=opts["providers"]),
                       dict(opts, parents=[opts["parents"][0]] * 5),
                       {k: v for k, v in opts.items() if k != "projection"},
                       {k: v for k, v in opts.items() if k != "parents"}):
            self.assertEqual(decide((files, site, choice)).reason.value, "invalid_input")
        with patch("jstring.java_projected_constants.projected", side_effect=ValueError("broken projection")):
            with self.assertRaisesRegex(ValueError, "broken projection"):
                decide((files, site, opts))
