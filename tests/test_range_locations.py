"""Guarded drawing values at complete returns and local right-hand sides."""

from unittest import TestCase

from tests.test_guarded_range import FACT, LIMITS, ask


VALUE = dict(LIMITS, selection="value")
DOMAIN = {k: LIMITS[k] for k in ("minParameter", "maxParameter")}


def drawings():
    yield "py", """def shade(x):
    if x < -1:
        return 0
    if x >= 7:
        return 7
    return x + 1
"""
    yield "go", """package paint
func shade(x int) int {
    if x < -1 { return 0 }
    if x >= 7 { return 7 }
    return x + 1
}
"""
    yield "rs", """fn shade(x: i32) -> i32 {
    if x < -1 { return 0; }
    if x >= 7 { return 7; }
    return x + 1;
}"""
    for ext, header in (
        ("java", "class Palette { static int shade(int x)"),
        ("c", "int shade(int x)"),
        ("cpp", "int shade(int x)"),
        ("js", "function shade(x)"),
        ("ts", "function shade(x: number): number"),
        ("tsx", "function shade(x: number): number"),
        ("ets", "function shade(x: number): number"),
    ):
        yield ext, header + """ {
    if (x < -1) { return 0; }
    if (x >= 7) { return 7; }
    return x + 1;
}""" + ("\n}" if ext == "java" else "")


class RangeLocations(TestCase):
    def check(self, src, term, policy, context, expected, path="Palette.py"):
        f = ask(src, term, policy, path).answer["facts"][FACT]
        self.assertEqual(f["comparison"], expected, f.get("reasons"))
        self.assertEqual(f["context"], context)
        return f

    def test_explicit_return_in_ten_languages(self):
        for ext, src in drawings():
            with self.subTest(ext=ext):
                f = self.check(src, "x + 1", VALUE, "return", "absent", "Palette." + ext)
                self.assertEqual((f["reached"], f["minimum"], f["maximum"]), (8, 0, 7))

    def test_local_initialization_and_reassignment_observe_different_ranges(self):
        src = """class Palette {
    static int shade(int x) {
        int tone = x + 2;
        if (tone < 0) { return 0; }
        if (tone > 6) { return 7; }
        tone = tone + 1;
        return tone;
    }
}"""
        first = self.check(src, "x + 2", VALUE, "local", "present", "Palette.java")
        next_value = self.check(src, "tone + 1", VALUE, "local", "absent", "Palette.java")
        self.assertEqual((first["reached"], next_value["reached"]), (51, 7))

    def test_complete_expression_required_and_capture_still_means_argument(self):
        src = "def shade(x):\n    tone = x + 2\n    return tone + 1\n"
        for selection, term in (("value", "tone"), ("value", "x"), ("capture", "x + 2"),
                                ("capture", "tone + 1")):
            with self.subTest(selection=selection, term=term):
                f = ask(src, term, dict(LIMITS, selection=selection), "Palette.py").answer["facts"][FACT]
                self.assertEqual(f["comparison"], "unknown")

    def test_divisor_in_local_and_return(self):
        policy = dict(DOMAIN, selection="divisor")
        for term, expected in (("12 // (x - 1)", "present"), ("12 // (2 * x + 1)", "absent")):
            with self.subTest(term=term):
                self.check(f"def shade(x):\n    tone = {term}\n    return tone\n",
                           term, policy, "local", expected)
                self.check(f"def shade(x):\n    return {term}\n", term, policy, "return", expected)

    def test_element_in_local_and_return(self):
        policy = dict(DOMAIN, selection="element")
        for limit, expected in ((3, "absent"), (4, "present")):
            prefix = ("def shade(x):\n    colors = [3, 5, 7]\n    if x < 0:\n        return 0\n"
                      f"    if x >= {limit}:\n        return 0\n")
            with self.subTest(limit=limit):
                self.check(prefix + "    tone = colors[x]\n    return tone\n",
                           "colors[x]", policy, "local", expected)
                self.check(prefix + "    return colors[x]\n",
                           "colors[x]", policy, "return", expected)

    def test_queue_replays_return_storage_and_tail_sites(self):
        from copy import deepcopy
        from jstring.review import review
        from jstring.review_queue import select
        from jstring.shape_schema import digest
        from tests.test_review_contract import record
        for path,source,term,context in (
                ("a.rs","fn shade(x: i32) -> i32 { x - x }","x - x","tail"),
                ("a.py","def shade(x):\n    return x - x\n","x - x","return"),
                ("a.go","package color\nfunc shade(x int) { t := x - x; emit(t) }","x - x","local")):
            with self.subTest(path=path):
                page = review(None,{path:source.encode()},[record(path,source,term)],captures="X",
                              facts=FACT,contract=VALUE)
                f = page["items"][0]["after"]["facts"][FACT]
                self.assertEqual(f.get("context"),context,f.get("reasons"))
                self.assertFalse(select(page,"guarded-range")[0])
                for change in ("location","context","offset"):
                    other = deepcopy(page)
                    g = other["items"][0]["after"]["facts"][FACT]
                    if change=="location":
                        del g["statementSite"]
                    elif change=="context":
                        g["context"] = "local" if context!="local" else "return"
                    else:
                        g["program"][0]["locations"][0]["byteOffset"]["start"] += 1
                    g["evidenceTag"] = digest({k:v for k,v in g.items() if k!="evidenceTag"})
                    self.assertTrue(select(other,"guarded-range")[0])
