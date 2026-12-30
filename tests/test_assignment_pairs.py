"""Assignment pairs on inert classroom Go, with no external fixtures required."""
from __future__ import annotations

import unittest

from evaluation.quality import assignment_pairs as oracle
from jstring import Inspector
from jstring.assignment_pairs import describe
from jstring.structure import enclosing


FILE = "Scene.go"


def _context(fragment, statement, occurrence=0):
    source = "package board\n// 舞台\n" + fragment + "\n"
    view = Inspector({FILE: source})
    start = -1
    for _ in range(occurrence + 1):
        start = source.encode().index(statement.encode(), start + 1)
    selected = view.evaluator.exact_node(FILE, start, start + len(statement.encode()))
    if selected is None:
        raise AssertionError("expected an exact assignment")
    unit = view._unit(enclosing(selected), "go")
    return source, (view._ensure_flow(), FILE, selected, unit)


def _result(fragment, statement, occurrence=0):
    return describe(*_context(fragment, statement, occurrence)[1])


class AssignmentPairTests(unittest.TestCase):
    def unknown(self, result):
        self.assertIs(result["complete"], False, result)
        self.assertTrue(result["reasons"])
        self.assertEqual(result["status"], "unknown")
        self.assertEqual(result["pairs"] + result["assumptions"], [])
        self.assertIsNone(result["assignment"])

    def test_simultaneous_read_and_ordered_writes(self):
        fragment = "func paint(first, last int) { first, first, last = last, first, last }"
        source, args = _context(fragment, "first, first, last = last, first, last")
        result = describe(*args)
        self.assertTrue(result["complete"])
        self.assertTrue(result["assumptions"])
        self.assertEqual(result["status"], "mixed")
        self.assertEqual([(r["status"], r["earlierWrite"], r["laterWrite"]) for r in result["pairs"]],
                         [("different", False, True), ("same", True, False), ("same", False, False)])
        self.assertEqual(result["pairs"][1]["left"]["declaration"]["byteOffset"]["start"],
                         source.encode().index(b"first"))
        result["pairs"][0]["right"]["declaration"].clear()
        self.assertTrue(describe(*args)["pairs"][0]["right"]["declaration"])
        self.assertNotIn("first", repr(describe(*args)))

    def test_go_declaration_visibility_and_inner_short_reuse(self):
        body = ("func draw(tile, page int) { tile, slot := page, 1; "
                "if slot > 0 { tile = tile; tile, block := slot, 2; tile = tile; _=block }; tile = tile }")
        source, args = _context(body, "tile = tile")
        outer = source.encode().index(b"tile, page")
        inner = source.encode().index(b"tile, block")
        for expected, row in zip((outer, inner, outer), (describe(*args), _result(body, "tile = tile", 1),
                                                        _result(body, "tile = tile", 2)), strict=True):
            self.assertEqual(row["status"], "same")
            self.assertEqual(row["pairs"][0]["left"]["declaration"]["byteOffset"]["start"], expected)
            self.assertEqual(row["pairs"][0]["right"]["declaration"]["byteOffset"]["start"], expected)

    def test_non_ascii_grouped_declarations_and_parentheses(self):
        fragment = "func draw() { var 左, 右 int; (左), 右 = (右), (左) }"
        source, args = _context(fragment, "(左), 右 = (右), (左)")
        result = describe(*args)
        self.assertEqual(result["status"], "different")
        lhs = result["pairs"][0]["left"]
        self.assertEqual(lhs["line"], 3)
        self.assertEqual(lhs["byteOffset"]["start"], source.encode().index("(左)".encode()))
        self.assertEqual(lhs["identifier"]["byteOffset"]["start"], lhs["byteOffset"]["start"] + 1)
        self.assertEqual(lhs["declaration"]["byteOffset"]["start"], source.encode().index("左".encode()))

    def test_fresh_elements_require_an_identical_local_base(self):
        for init in ("var slots [9]int", "slots:=[]int{4,5,6}", "slots:=&[6]int{4}", "var slots=[8]int{3}"):
            for index, status in ((1, "same"), (2, "different")):
                selected = f"slots[1] = slots[{index}]"
                result = _result("func draw() { " + init + "; " + selected + " }", selected)
                self.assertEqual(result["status"], status)
                pair, = result["pairs"]
                self.assertEqual((pair["left"]["element"], pair["right"]["element"]), (1, index))
                self.assertEqual(pair["left"]["declaration"], pair["right"]["declaration"])
        for init in ("slots:=[]int{}", "slots:=[]int{4}", "slots:=map[int]int{1:4}",
                     "slots:=[]int{4,5}; slots=slots[:1]", "var slots [4]int; alias:=&slots; _=alias",
                     "var slots *[6]int", "var slots []int", "slots:=[]int{2:5}"):
            selected = "slots[1] = slots[1]"
            self.unknown(_result("func draw() { " + init + "; " + selected + " }", selected))

    def test_all_or_nothing_when_any_position_is_uncertain(self):
        for stmt in ("a, b = a, a+1", "a, _ = a, b", "a, b = a, pick(b)",
                     "a, list[1] = a, list[1]", "a, b = a, list[b]", "a, b = a, missing"):
            fragment = ("func pick(i int) int { return i }\n"
                        "func draw(a, b int) { var list [4]int; " + stmt + " }")
            self.unknown(_result(fragment, stmt))
        self.unknown(_result("func draw(a int) { a, a := 2, 3; a = a }", "a = a"))
        self.unknown(_result("func draw(a int) { a, _ := 2, 3; a = a }", "a = a"))

    def test_different_tree_or_nonstatement_is_unsupported(self):
        source = "func draw(a int) { a = (a) }"
        _, first = _context(source, "a = (a)")
        _, other = _context(source, "a = (a)")
        self.unknown(describe(*first[:2], other[2], first[3]))
        self.unknown(describe(*first[:3], other[3]))
        self.unknown(describe(first[0], "Other.go", *first[2:]))
        self.unknown(_result(source, "(a)"))
        self.unknown(_result("func draw(a int) { a += a }", "a += a"))

    def test_local_registration_and_forged_evidence(self):
        questions = oracle.hand()
        self.assertEqual(oracle.inventory(questions)["pairs"], {"same": 67, "different": 94})
        result = oracle.run(questions, "typed")
        self.assertEqual(result["counts"], {"conditional": 73, "protected": 24})
        self.assertEqual(result["positions"], {"same/conditional": 67, "different/conditional": 94})
        answer = result["rows"][0]["answer"]
        answer["pairs"][0]["left"]["declaration"]["byteOffset"]["start"] += 1
        self.assertEqual(oracle.grade(questions[0], answer, "typed"), "invalid-evidence")

    def test_reject_unpinned_public_data(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "LICENSE").write_bytes(b"unrelated")
            with self.assertRaisesRegex(ValueError, "unexpected fixture bytes"):
                oracle.public(root)
