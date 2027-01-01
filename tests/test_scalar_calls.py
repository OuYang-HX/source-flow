"""Local references and nested scalar calls are instantiated in invocation order."""
import json
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Reason, Request
from jstring.direct_calls import IndexLimit
from jstring.review import review
from jstring.review_context import context_json
from tests.test_local_components import rows, span
from tests.test_review_contract import record
from tests.test_scalar_components import FILE, OPTIONS, answer

MODEL = dict(OPTIONS, effects="scalar-calls")
DRAW = "int draw(int shade) { %s return mark(ink); }"


def graph(src):
    decision = answer(src, "ink", MODEL)
    if decision.reason != Reason.SOLVED:
        raise AssertionError(decision)
    return rows(decision)


def leaves(src):
    return [span(src, n["site"]) for n in graph(src)["nodes"] if n["kind"] in {"literal", "parameter"}]


class ScalarCalls(TestCase):
    def test_actual_aliases_observe_sequential_updates(self):
        header = "void wash(int &a, int &b) { a = 13; b = a + 2; } "
        for target in ("ink", "brush"):
            src = header + DRAW % f"int ink = shade; int &brush = ink; wash(brush, {target});"
            self.assertEqual(leaves(src), ["13", "2"])
            info, = graph(src)["callEffects"]
            self.assertEqual((info["mode"], info["references"]), ("body", [0, 1]))
            self.assertEqual(span(src, info["target"]), "wash")
            self.assertEqual(answer(src, "ink").reason, Reason.UNSUPPORTED)

    def test_same_local_passed_by_value_and_reference(self):
        header = "void wash(int &p, int backup) { p = 1; p = backup; backup = 3; } "
        src = header + DRAW % "int ink = shade; wash(ink, ink);"
        self.assertEqual(leaves(src), ["shade"])
        self.assertEqual(leaves(src + " int copy() { return draw(8); }"), ["8"])

    def test_nested_write_through_and_call_site_separation(self):
        src = ("void tint(int &a, int b) { a = b; } "
               "void fix(int &a, int b) { int &alias = a; tint(alias, b); } "
               + DRAW % "int ink; fix(ink, shade); fix(ink, 11);")
        self.assertEqual(leaves(src), ["11"])
        self.assertEqual([c["depth"] for c in graph(src)["callEffects"]], [1, 2, 1, 2])
        self.assertEqual(leaves(src.replace("fix(ink, 11);", "")), ["shade"])

    def test_unknown_retains_escaped_references_but_not_temporaries(self):
        src = DRAW % "int ink = shade; vary((ink + 2), +ink, !ink);"
        self.assertEqual(leaves(src), ["shade"])
        self.assertEqual(graph(src)["callEffects"][0]["possibleReferences"], [])
        self.assertEqual(answer(src.replace("+ink", "(ink)"), "ink", MODEL).reason, Reason.UNSUPPORTED)
        header = "void clear(int &a) { a = 7; } "
        escaped = header + DRAW % "int ink = shade; vary(ink); clear(ink);"
        self.assertEqual(leaves(escaped), ["7"])
        for expr in ("later(3);", "later(ink + 1);", "later();"):
            self.assertEqual(answer(escaped.replace("return mark", expr+" return mark"), "ink", MODEL).reason,
                             Reason.UNSUPPORTED)

    def test_opaque_nested_alias_is_propagated(self):
        header = "void keep(int &p) { adjust(p); p = 4; } "
        for target, expected in (("int &p", Reason.UNSUPPORTED), ("int p", Reason.SOLVED)):
            src = header.replace("int &p", target) + DRAW % "int ink = shade; keep(ink); later();"
            self.assertEqual(answer(src, "ink", MODEL).reason, expected)

    def test_limits_and_rejections_never_return_partial_origins(self):
        for src in (
            "void adjust(int &a) { if (a) a = 4; } " + DRAW % "int ink = shade; adjust(ink);",
            "void adjust(int &a) { adjust(a); } " + DRAW % "int ink = shade; adjust(ink);",
            DRAW % "int ink = shade; adjust(&ink);",
            DRAW % "int ink = shade; adjust(ink++);",
            DRAW % "int ink = shade; adjust(static_cast<int&>(ink));",
            DRAW % "int ink = shade; adjust(ink);",
        ):
            result = answer(src, "ink", MODEL)
            self.assertEqual(result.reason, Reason.UNSUPPORTED)
            self.assertEqual(rows(result)["nodes"], [])
            self.assertNotIn("callEffects", rows(result))
        src = DRAW % ("int ink = shade; " + "adjust(2); " * 65)
        self.assertEqual(answer(src, "ink", MODEL).reason, Reason.EXHAUSTED)
        with patch("jstring.direct_calls.DirectCalls.resolve", side_effect=IndexLimit()):
            self.assertEqual(answer(DRAW % "int ink = 9; adjust(ink);", "ink", MODEL).reason, Reason.EXHAUSTED)
        with patch("jstring.direct_calls.DirectCalls.resolve", side_effect=TypeError("unexpected")):
            with self.assertRaisesRegex(TypeError, "unexpected"):
                answer(DRAW % "int ink = 9; adjust(ink);", "ink", MODEL)

    def test_no_callee_lookup_for_suffix_or_cache_leak(self):
        src = "int draw(int shade){int ink = 6; mark(ink); adjust(ink); return 1;}"
        with patch("jstring.direct_calls.DirectCalls.resolve", side_effect=AssertionError):
            self.assertEqual(leaves(src), ["6"])
        text = "void set(int &x) { x = 8; } " + DRAW % "int ink = 7; set(ink);"
        ix = text.index("mark(")+5
        request = Request(FILE, ix, ix+3, "argument_sources", MODEL)
        view = Inspector({FILE: text})
        a, b = view.decide_many([request, request])
        rows(a)["callEffects"][0]["references"].clear()
        self.assertEqual(rows(b)["callEffects"][0]["references"], [0])

    def test_prototypes_and_conflicting_names(self):
        header = "void paint(int); void set(int&); void set(int &p) { p = 5; } "
        src = header + DRAW % "int ink = shade; set(ink);"
        self.assertEqual(leaves(src), ["5"])
        for extra in ("void set(bool &); ", "void set(int &p) { p = 2; } ", "void set(int); "):
            self.assertEqual(answer(extra + src, "ink", MODEL).reason, Reason.UNSUPPORTED)
        src = ("void paint(int); void use(int copy){copy = 4;} "
               + DRAW % "int ink = shade; use(ink);" + " int copy() { return draw(6); }")
        self.assertEqual(leaves(src), ["6"])

    def test_prototype_proves_by_value_but_does_not_revoke_old_escapes(self):
        base = DRAW % "int ink = shade; inspect(ink);"
        for decl in ("void inspect(int); ", "void inspect(int n); void inspect(int); "):
            src = decl + base
            self.assertEqual(leaves(src), ["shade"])
            effect, = graph(src)["callEffects"]
            self.assertEqual((effect["mode"], effect["possibleReferences"]), ("prototype", []))
        for src in ("void inspect(int&); " + base, base + " void inspect(int);",
                    "void inspect(int); void inspect(int&); " + base,
                    "void inspect(int); " + base.replace("inspect(ink)", "hold(ink); ink = 9; inspect(ink)")):
            self.assertEqual(answer(src, "ink", MODEL).reason, Reason.UNSUPPORTED)

    def test_reference_initializer_depth_is_bounded(self):
        for depth, expected in ((48, Reason.SOLVED), (49, Reason.EXHAUSTED)):
            expr = "("*depth + "shade" + ")"*depth
            for options in (MODEL, OPTIONS):
                self.assertEqual(answer(DRAW % f"int &ink = {expr};", "ink", options).reason, expected)

    def test_cached_suffix_is_charged_on_the_longest_path(self):
        src = ("void fix(int &x){x = 1;} void touch(int &x){fix(x);} void tint(int &x){touch(x);} "
               "int draw(int ink){return mark(ink);} "
               "void stripe(int p){draw(p);} void layer(int p){draw(p);} "
               "void row(int p){layer(p);} void layout(int p){stripe(p); row(p);} "
               "void scene(){int p = 0; tint(p); layout(p);}")
        self.assertEqual(answer(src, "ink", MODEL).reason, Reason.EXHAUSTED)
        self.assertEqual(leaves(src.replace("tint(p)", "touch(p)")), ["1"])
        # Cutting the edge still leaves an independently callable row(p).
        detached = src.replace("stripe(p); row(p);", "stripe(p);")
        self.assertCountEqual(leaves(detached), ["1", "p"])
        short = detached.replace("void layer(int p){draw(p);} void row(int p){layer(p);} ", "")
        self.assertEqual(leaves(short), ["1"])

    def test_context_carries_counts_only(self):
        src = "void wash(int &a) { a = 87654; } " + DRAW % "int ink = shade; wash(ink); vary(ink+3);"
        data = {FILE: src.encode()}
        records = [record(FILE, src, "ink")]
        report = review(data, data, records, before_records=records, captures="X",
                        facts="argument_sources", contract=MODEL)
        page = context_json(report)
        self.assertNotIn(b"87654", page)
        result = json.loads(page)["items"][0]["after"]["facts"]["argument_sources"]
        self.assertEqual((result["effects"], result["resolvedHelpers"], result["opaqueCalls"]),
                         ("scalar-calls", 1, 1))
