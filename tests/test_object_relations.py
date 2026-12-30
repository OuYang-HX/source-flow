"""Independent static probes on tiny drawing statements. No Java is run."""

from copy import deepcopy
from itertools import product
import operator
import unittest

from jstring import Inspector
from jstring.object_relations import describe
from jstring.structure import enclosing

FILE = "Sheet.java"
START = "Brush x = new Brush(); Brush y = new Brush(); Brush out = x; "
COPY = "static Brush copy(Brush color) { return color; }"


def selection(text, *, params="boolean a", target="return out;", helpers=""):
    src = (
        "class Brush { Brush next; boolean dark; }\n// 紙の色\nclass Sheet {\n"
        + "static Brush pick("
        + params
        + ") {\n"
        + text
        + " return out;\n}\n"
        + helpers
        + "\n}"
    )
    view = Inspector({FILE: src})
    start = src.encode().index(target.encode())
    node = view.evaluator.exact_node(FILE, start, start + len(target.encode()))
    assert node is not None
    unit = view._unit(enclosing(node), "java")
    return view, (view._ensure_flow(), FILE, node, unit)


def original(view, args):
    return view.at(FILE, *args[2].byte_range, facts="object_paths")["facts"]["object_paths"]


def expand(result):
    rows = {}
    for group in result["groups"]:
        bits = group["valuationSet"]
        while bits:
            bit = bits & -bits
            position = bit.bit_length() - 1
            assert position not in rows
            rows[position] = group["objects"]
            bits ^= bit
    return rows


def same_allocation(report, objects):
    sites = {
        item["id"]: (item["byteOffset"]["start"], tuple(c["byteOffset"]["start"] for c in item["context"]))
        for item in report["allocations"]
    }
    return tuple(sites[i] if i is not None else None for i in objects)


class ObjectRelationsTest(unittest.TestCase):
    def test_late_boolean_witness(self):
        params = ", ".join("boolean flag" + str(i) for i in range(16))
        view, args = selection(START + "if (flag15) out = y;", params=params)
        self.assertFalse(original(view, args)["complete"])
        r = describe(*args)
        self.assertEqual((r["projectedCombinations"], r["fullCombinations"]), (2, 65536))
        self.assertEqual([g["fullCount"] for g in r["groups"]], [32768, 32768])
        self.assertEqual([g["fullWitness"] for g in r["groups"]], [0, 32768])
        self.assertEqual([f["ordinal"] for f in r["ignoredFlags"]], list(range(15)))
        self.assertEqual([f["ordinal"] for f in r["inputFlags"]], [15])
        self.assertLess(r["transfers"], 16)

    def test_retained_correlation_and_position(self):
        text = START + "if (a) x.next = y; else x.next = y; out = x.next; if (!a) out = x;"
        v, args = selection(text)
        old = deepcopy(original(v, args))
        r = describe(*args)
        self.assertGreater(r["joins"], 0)
        rows = expand(r)
        self.assertEqual(rows[0][2], rows[0][0])
        self.assertEqual(rows[1][2], rows[1][1])
        r["groups"][0]["objects"].clear()
        self.assertEqual(len(describe(*args)["groups"][0]["objects"]), 3)
        self.assertEqual(original(v, args), old)
        self.assertEqual({e["kind"] for e in r["fields"]}, {"write", "read"})

    def test_early_return_and_short_circuit(self):
        _, args = selection(
            START + "if (a && b) return x; out = y;", params="boolean a, boolean b, boolean c"
        )
        r = describe(*args)
        self.assertEqual((r["reachingProjected"], r["reachingFull"]), (3, 6))
        self.assertEqual(len(r["groups"]), 1)
        self.assertEqual(r["groups"][0]["valuationSet"], 0b111)
        self.assertEqual(len(r["inputFlags"]), 2)

    def test_all_kills_and_partial_kills(self):
        flags = "boolean a, boolean b"
        _, a = selection(START + "if (a) b = true; else b = false; if (b) out = y;", params=flags)
        _, b = selection(START + "if (a) b = true; if (b) out = y;", params=flags)
        self.assertEqual([f["ordinal"] for f in describe(*a)["inputFlags"]], [0])
        self.assertEqual([f["ordinal"] for f in describe(*b)["inputFlags"]], [0, 1])
        self.assertFalse(describe(a[0], *b[1:])["complete"])

    def test_selected_statement_caps_projection(self):
        text = START + "out = y; if (a) out = x;"
        _, args = selection(text, target="out = y;")
        r = describe(*args)
        self.assertEqual((r["projectedCombinations"], r["fullCombinations"]), (1, 2))
        self.assertEqual(r["pairs"][2]["relation"], "must")
        _, bad = selection(text, target="out = y")
        self.assertFalse(describe(*bad)["complete"])

    def test_call_quota_must_not_merge_different_counts(self):
        # Two constructors plus 62 ordinary helper calls fill the allowance.
        # Only one branch pays for a further call before the common suffix.
        prefix = START + "if (a) out = copy(x); else out = x; "
        for repeats, complete in ((61, True), (62, False)):
            _, args = selection(prefix + "out = copy(x); " * repeats, helpers=COPY)
            result = describe(*args)
            self.assertEqual(result["complete"], complete)
            if not complete:
                self.assertIn("call limit", result["reasons"][0])
                self.assertEqual((result["groups"], result["pairs"]), ([], []))

    def test_failure_after_partial_progress_is_not_a_census(self):
        _, args = selection(START + "if (a) out = y;")
        first = describe(*args)
        self.assertTrue(first["complete"])
        self.assertEqual(describe(*args, max_work=first["work"]), first)
        for limit in (first["work"] - 1, 0, True, 16385):
            stopped = describe(*args, max_work=limit)
            self.assertFalse(stopped["complete"])
            self.assertFalse(
                any(stopped[k] for k in ("variables", "groups", "pairs", "allocations", "fields", "calls"))
            )
            self.assertIsNone(stopped["reachingFull"])

    def test_unknown_is_not_a_distinct_object(self):
        _, args = selection(START + "if (a) out = null;")
        r = describe(*args)
        self.assertTrue(r["variables"][2]["unknown"])
        self.assertEqual([e["relation"] for e in r["pairs"]], ["distinct", "unknown", "unknown"])

    def test_forked_heap_and_overwrites_against_closed_form(self):
        operators = {"&&": operator.and_, "||": operator.or_, "==": operator.eq, "!=": operator.ne}
        for left, right, flip in product(operators, operators, (False, True)):
            with self.subTest(left=left, right=right, flip=flip):
                text = (
                    START + "x.next = y; if (a " + left + " b) x.next = x; "
                    "if (c) y = x; out = x.next; if ("
                    + ("!" if flip else "")
                    + "a "
                    + right
                    + " c) out = x;"
                )
                view, args = selection(text, params="boolean a, boolean b, boolean c")
                r = describe(*args)
                self.assertTrue(r["complete"], r["reasons"])
                old = original(view, args)
                self.assertTrue(old["complete"], old["reasons"])
                self.assertEqual(len(r["inputFlags"]), 3)
                rows = expand(r)
                self.assertEqual(len(rows), 8)
                for path in old["paths"]:
                    m = path["mask"]
                    a, b, c = (bool(m & (1 << i)) for i in range(3))
                    ids = rows[m]
                    self.assertEqual(ids[0] == ids[1], c)
                    self.assertEqual(
                        ids[0] == ids[2], operators[left](a, b) or operators[right](a != flip, c)
                    )
                    self.assertEqual(same_allocation(r, ids), same_allocation(old, path["objects"]))


if __name__ == "__main__":
    unittest.main()
