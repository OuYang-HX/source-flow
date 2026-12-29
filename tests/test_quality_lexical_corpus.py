"""Offline scorer tests with neutral synthetic snippets and no upstream files."""
import unittest

from evaluation.quality.lexical_corpus import classify, inventory


def label(line, column, name):
    return (f"F823.py:{line}:{column}: F823 Local variable \x60{name}\x60 "
            "referenced before assignment\n").encode()


def answer(fact, **fields):
    return {"byteOffset": {"start": 2, "end": 5},
            "facts": {fact: dict(complete=True, reasons=[], **fields)}}


class LexicalCorpusTests(unittest.TestCase):
    def test_read_pool_is_independent_of_warning_membership(self):
        source = ("# 布局\ndef row(width):\n    pad += width\n"
                  "    return paint(value=width.size)\n").encode()
        manifest = inventory(source, label(3, 5, "pad"))
        self.assertEqual((manifest["warnings"], manifest["silent"]), (1, 3))
        names = [source[slice(*row["span"])] for row in manifest["positions"]]
        self.assertEqual(names, [b"pad", b"width", b"paint", b"width"])
        self.assertEqual(sum(manifest["roles"].values()), manifest["identifiers"])

    def test_misaligned_and_duplicate_diagnostics_are_rejected(self):
        source = "def draw():\n    return 栏宽\n    栏宽 = 2\n".encode()
        marker = label(2, 12, "栏宽")
        manifest = inventory(source, marker)
        span = manifest["positions"][0]["span"]
        self.assertEqual(source[slice(*span)], "栏宽".encode())
        for wrong in (b"", marker * 2, label(2, 11, "栏宽"), label(3, 5, "栏宽")):
            with self.assertRaises(ValueError):
                inventory(source, wrong)

    def test_repeated_text_keeps_two_positions(self):
        function = b"def row():\n    return gap\n    gap = 1\n"
        manifest = inventory(function * 2, label(2, 12, "gap") + label(5, 12, "gap"))
        self.assertEqual(manifest["warnings"], 2)
        self.assertEqual(manifest["distinctWarningFunctions"], 1)
        self.assertEqual(manifest["distinctWarningLines"], 1)

    def test_binding_requires_exact_complete_reason_free_identity(self):
        for status, category in (("missing", "review"), ("mixed", "review"),
                                 ("assigned", "assigned"), ("unknown", "unknown")):
            row = answer("binding", byteOffset={"start": 2, "end": 5}, status=status)
            self.assertEqual(classify(row, "binding", (2, 5))[0], category)
        for fields in ({"byteOffset": {"start": 3, "end": 5}}, {"complete": False},
                       {"reasons": ["incomplete"]}):
            row = answer("binding", byteOffset={"start": 2, "end": 5}, status="missing")
            row["facts"]["binding"].update(fields)
            self.assertEqual(classify(row, "binding", (2, 5))[0], "unknown")

    def test_legacy_facts_require_a_selected_read(self):
        use = {"id": 4, "byteOffset": {"start": 2, "end": 5}, "mayBeUnassigned": True,
               "definitelyInitialized": True, "definitions": [1], "reasons": []}
        for fact, expected in (("reaching", "review"), ("initialization", "assigned")):
            item = answer(fact, selectedUses=[4], uses=[use])
            self.assertEqual(classify(item, fact, (2, 5))[0], expected)
            item["facts"][fact]["selectedUses"] = []
            self.assertEqual(classify(item, fact, (2, 5))[0], "unknown")


if __name__ == "__main__":
    unittest.main()
