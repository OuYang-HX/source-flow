"""Track write history separately from the graph visible at the hand-off."""
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_review_contract import record

PATH, TOOL = "art/page.py", "art/tool.py"
FACT = "object_writes"
TERM = "emit(a)"
LOCAL = dict(marker="seal", writer="edit", helpers="locals")
LINKED = dict(LOCAL, helpers="snapshot")
MAIN = """from tool import edit

def draw():
    a = [[1]]
    b = [[2]]
    seal(a)
    edit(a,b)
    emit(a)
"""
EDIT = """def edit(left, right):
    stroke(right)

def stroke(row):
    row[0][0] = 9
"""


def report(old, new):
    def snapshot(src):
        return {PATH: MAIN.encode(), TOOL: src.encode()}
    records = [record(PATH, MAIN, TERM)]
    return review(snapshot(old), snapshot(new), records, before_records=records, whole_match=True,
                  facts=FACT, contract=LINKED)


def ask(lines, policy=LOCAL, edit="x[0] = 9"):
    src = "def edit(x):\n    " + edit + "\n\ndef draw():\n    a = [[1]]\n    "
    src += "\n    ".join([*lines, TERM]) + "\n"
    a = src.index(TERM)
    return Inspector({PATH: src}).decide(Request(PATH, a, a+len(TERM), FACT, policy)).to_dict()


class ObjectWrites(TestCase):
    def test_history_survives_detach_restore_and_rebinding(self):
        for rows, expected in [
                (["row = a[0]", "seal(a)", "a[0] = [2]", "edit(row)"], "present"),
                (["seal(a)", "a[0] = [2]", "edit(a[0])"], "absent"),
                (["seal(a)", "edit(a[0])", "a[0][0] = 1"], "present"),
                (["edit(a[0])", "seal(a)"], "absent"),
                (["seal(a)", "a = [[9]]", "edit(a[0])"], "absent")]:
            with self.subTest(rows=rows):
                f = ask(rows)["answer"]["facts"][FACT]
                self.assertEqual(f["comparison"], expected)
                self.assertEqual(len(f["marker"]["protected"]), 2)

    def test_all_writers_or_only_the_named_one(self):
        rows = ["seal(a)", "a[0][0] = 1", "edit(a[0])"]
        f = ask(rows, edit="x = [7]")["answer"]["facts"][FACT]
        self.assertEqual(f["comparison"], "absent")
        f = ask(rows, dict(marker="seal", helpers="locals"), edit="x = [7]")["answer"]["facts"][FACT]
        self.assertEqual(f["matchingWrites"], [0])
        self.assertEqual(f["writes"][0]["frame"], 0)

    def test_cycles_and_multiple_writes(self):
        f = ask(["a[0] = a", "seal(a)", "edit(a)"], edit="x[0] = x\n    x[0] = x")["answer"]["facts"][FACT]
        self.assertEqual(len(f["marker"]["protected"]), 1)
        self.assertEqual(f["matchingWrites"], [1, 2])

    def test_cross_file_writer_includes_its_callees(self):
        other = EDIT.replace("stroke(right)", "stroke(left)")
        for old, new, count in ((EDIT, EDIT, 0), (EDIT, other, 1), (other, EDIT, 1)):
            data = report(old, new)
            self.assertEqual(len(select(data, "object-writes")[0]), count)
        data = report(EDIT, other)
        f = data["items"][0]["after"]["facts"][FACT]
        self.assertEqual(f["matchingWrites"], [0])
        self.assertEqual(f["writes"][0]["frame"], 2)
        payload = context_json(data, queue="object-writes")
        self.assertIn(TOOL.encode(), payload)
        self.assertNotIn(b"stroke", payload)

    def test_unresolved_annotation_or_role(self):
        for steps in (["edit(a)"], ["seal(a)", "seal(a)", "edit(a)"],
                      ["seal(a[0][0])", "edit(a)"], ["seal(a)"], ["seal(a)", "blur(a)", "edit(a)"]):
            self.assertEqual(ask(steps)["reason"], "unsupported")
        for params in (dict(LOCAL, writer="seal"), dict(LOCAL, writer=True), dict(LOCAL, helpers="other")):
            self.assertEqual(ask(["seal(a)"], params)["reason"], "invalid_input")

    def test_retagging_a_mismatched_log_is_insufficient(self):
        original = report(EDIT, EDIT)
        for change in (lambda f: f.update(writes=[]), lambda f: f["marker"].update(protected=[]),
                       lambda f: f["calls"][0].update(writerRole=False),
                       lambda f: f["writes"][0].update(frame=0),
                       lambda f: f["helperTrace"]["steps"].pop(2),
                       lambda f: f["helperTrace"]["steps"][3]["arguments"].reverse()):
            data = deepcopy(original)
            f = data["items"][0]["after"]["facts"][FACT]
            change(f)
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k != "evidenceTag"})
            self.assertTrue(select(data, "object-writes")[0])

    def test_index_and_returned_row_through_an_imported_call(self):
        src = MAIN.replace("    b = [[2]]", "    b = [[2], a[0]]")
        item = record(PATH, src, TERM)
        for index, expect in (("len(right) - 1", 1), ("0", 0), ("missing", 1)):
            tool = "def edit(left, right):\n    row = right[" + index + "]\n    row[0] = 2\n"
            data = review(None, {PATH:src.encode(), TOOL:tool.encode()}, [item],
                          whole_match=True, facts=FACT, contract=LINKED)
            self.assertEqual(len(select(data, "object-writes")[0]), expect)
            if index == "missing":
                self.assertEqual(data["items"][0]["after"]["facts"][FACT]["comparison"], "unknown")
