"""Inert palette handles forwarded by value in native drawing lessons."""
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_write_keys import FACT, OPTIONS, QUEUE, fact, page

RULE = dict(OPTIONS, handles={"create": "fresh", "write": "stamp"})
FILES = ("Panel.c", "Panel.cpp", "Panel.rs")


def drawing(path):
    if path.endswith(".rs"):
        head = ("fn stripe(m: i32, key: &str) { stamp(m, key); }\n"
                "fn sketch(a: &str, b: &str, p: bool) {\n"
                "let mut x = fresh(); let mut y = fresh(); let mut z = y; if p ")
    else:
        flag = "_Bool" if path.endswith(".c") else "bool"
        head = ("void stripe(int m, const char *key) { stamp(m, key); }\n"
                f"void sketch(const char *a, const char *b, {flag} p) {{\n"
                "int x = fresh(); int y = fresh(); int z = y; if (p) ")
    return head + '{ z = x; } stripe(z, a); stamp(y, b); stamp(x, "fill"); show(x); }'


class NativeWriteKeys(TestCase):
    def check(self, path, src, expected, opts=RULE):
        report = page(src, path, opts)
        self.assertEqual(fact(report)["comparison"], expected, path)
        self.assertEqual(bool(select(report, QUEUE)[0]), expected != "absent")
        return report

    def test_rebound_copy_and_direct_helper(self):
        for path in FILES:
            f = fact(self.check(path, drawing(path), "present"))
            self.assertEqual([len(r["events"]) for r in f["routes"]], [1, 2] * 4)
            i, j = f["witness"]
            self.assertEqual((i % 2, j % 2), (1, 1))
            self.assertNotEqual(i // 4, j // 4)

    def test_separate_boards_and_fixed_outside_key(self):
        for path in FILES:
            src = drawing(path)
            self.check(path, src.replace("z = x;", "z = y;"), "absent")
            self.check(path, src.replace("stripe(z, a)", 'stripe(z, "edge")'), "absent")
            report = deepcopy(self.check(path, src, "absent", dict(RULE, allowedKeys=["rim", "edge", "fill"])))
            f = fact(report)
            f["routes"][1]["events"][0]["key"] = False
            f["evidenceTag"] = digest({k: v for k, v in f.items() if k != "evidenceTag"})
            self.assertTrue(select(report, QUEUE)[0])

    def test_unproven_handles_and_calls(self):
        for path in FILES:
            src = drawing(path)
            for old, new in (("stripe(z, a)", "mist(z, a)"), ("stamp(m, key)", "stripe(m, key)"),
                             ("x = fresh()", "x = 1"), ("stamp(y, b)", "stamp(y, x)")):
                with self.subTest(path=path, change=new):
                    self.check(path, src.replace(old, new), "unknown")
            clash = "fn stamp(m: i32, k: &str) {}" if path.endswith(".rs") else "void stamp(int m, const char *k) {}"
            self.check(path, clash + "\n" + src, "unknown")
            self.check(path, src, "unknown", dict(RULE, keyInputs=[dict(index=3, values=["rim", "edge"])]))

    def test_roles_are_explicit_and_do_not_cross_languages(self):
        for path in FILES:
            src = drawing(path).replace("fresh(", "canvas(").replace("stamp(", "mark(")
            self.check(path, src, "unknown", OPTIONS)
            self.check(path, src, "unknown")
            roles = dict(create="canvas", write="mark")
            self.check(path, src, "present", dict(RULE, handles=roles))
        self.check("Panel.py","def draw(a, b, p):\n    x = {}\n    show(x)\n","unknown")

    def test_native_proofs_require_handle_assumptions(self):
        for path in FILES:
            report = self.check(path, drawing(path).replace("z = x;", "z = y;"), "absent")
            f = fact(report)
            del f["storage"]
            f["evidenceTag"] = digest({k: v for k, v in f.items() if k != "evidenceTag"})
            self.assertTrue(select(report, QUEUE)[0])

    def test_no_implicit_casts_or_noncopying_storage(self):
        for path in FILES:
            src = drawing(path)
            self.check(path, src.replace("z = x;", "z = a;"), "unknown")
            if path.endswith(".rs"):
                self.check(path, src.replace("let mut z", "let z"), "unknown")
            else:
                self.check(path, src.replace("int z", "int *z"), "unknown")
                bad = [dict(index=0, values=["ink", "ink\x00more"]), RULE["keyInputs"][1]]
                self.check(path, src, "unknown", dict(RULE, keyInputs=bad))

    def test_invalid_handle_contract(self):
        path = FILES[0]
        src = drawing(path)
        start = src.index("show(x)")
        for roles in ({"create": "fresh"}, {"create": "fresh", "write": "fresh"}, {"create": 1, "write": "stamp"}):
            req = Request(path, start, start + 7, FACT, dict(RULE, handles=roles))
            self.assertEqual(Inspector({path: src}).decide(req).reason.value, "invalid_input")
