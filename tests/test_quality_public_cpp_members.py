"""No external fixtures or analyzer needed for these protocol-only checks."""
import unittest

from evaluation.quality import public_cpp_members as cpp


def _fixture():
    return ("// RUN: inert test metadata\n"
            "class Mosaic {\n"
            "  Mosaic(const Mosaic &);\n"
            "};\n"
            "// CHECK-MESSAGES: [[@LINE-3]]:7: warning: class 'Mosaic' defines a copy constructor "
            "but does not define a copy assignment operator [cppcoreguidelines-special-member-functions]\n"
            "struct Canvas {};\n")


def _partial(label):
    return dict(kind="copy-members", complete=False, reasons=["declaration only"],
                line=label["site"]["line"], byteOffset=label["site"]["byteOffset"], record=label["record"],
                assumptions=["C++23 declaration rules"], copyConstructor=label["members"]["copyConstructor"],
                copyAssignment=dict(form="implicit", site=None))


class PublicMemberProtocolTests(unittest.TestCase):
    def test_comment_free_anonymization_preserves_all_offsets(self):
        text = _fixture()
        masked = cpp._blind(text)
        self.assertEqual(len(masked), len(text))
        self.assertNotIn("Mosaic", masked)
        self.assertNotIn("CHECK-", masked)
        rows, meta = cpp._scan("Study.cpp", text, "default")
        self.assertEqual([x["copyLabels"] for x in meta["classes"]], [2, 0])
        first, second = [y for _, y in rows]
        self.assertIsNone(second["message"])
        self.assertEqual(second["upstream"], {})
        self.assertEqual(first["upstream"], dict(copyConstructor=True, copyAssignment=False))
        bounds = first["site"]["byteOffset"]
        replacement = masked[bounds["start"]:bounds["end"]]
        # The declaration, constructor and its parameter repeat the type.
        self.assertEqual(masked.count(replacement), 3)
        actual = first["members"]["copyConstructor"]["site"]["byteOffset"]
        self.assertEqual(text[actual["start"]:actual["end"]], "Mosaic(const Mosaic &);")

    def test_reject_orphan_and_changed_grammar(self):
        for bad in (_fixture().replace(":7:", ":8:"), _fixture().replace("LINE-3", "LINE+1"),
                    _fixture().replace("const Mosaic", "int"), _fixture().replace("'Mosaic'", "'Row'"),
                    _fixture() + "unclassified line\n"):
            with self.assertRaises(ValueError):
                cpp._scan("Study.cpp", bad, "default")

    def test_partial_is_distinct_from_complete_and_unstable(self):
        pairs, _ = cpp._scan("Study.cpp", _fixture(), "default")
        label = dict(pairs[0][1], id=1)
        fact = _partial(label)
        row = dict(id=1, first=fact, repeat=fact)
        report = cpp._audit([label], [row])
        modern = report["upstream"]["modern"]
        self.assertEqual(modern["declaration"]["TP"], 1)
        self.assertEqual(modern["declaration"]["TN"], 1)
        self.assertEqual(modern["completeOnly"]["unresolvedPositive"], 1)
        self.assertEqual(modern["completeOnly"]["unresolvedNegative"], 1)
        self.assertEqual(cpp._observe(label, dict(row, repeat={})), ("unstable", {}))
        with self.assertRaises(ValueError):
            cpp._audit([label], [dict(row, id=2)])

    def test_unmentioned_axis_does_not_become_a_negative(self):
        text = _fixture().replace("a copy assignment operator", "a destructor")
        rows, _ = cpp._scan("Study.cpp", text, "default")
        label = dict(rows[0][1], id=1)
        fact = _partial(label)
        report = cpp._audit([label], [dict(id=1, first=fact, repeat=fact)])
        self.assertEqual(report["upstream"]["modern"]["declaration"]["total"], 1)
        self.assertEqual(report["sourceAudit"]["warning/exact"], 2)

    def test_cluster_disagreement_and_confusion(self):
        values = [("a", "x", True, True, True), ("a", "x", True, False, True),
                  ("b", "y", False, True, True), ("c", "z", False, None, False)]
        counts = cpp._scores(values)
        self.assertEqual(counts["distinct"]["total"], 3)
        self.assertEqual(counts["distinct"]["unresolvedPositive"], 1)
        self.assertEqual(counts["declaration"]["TP"], 1)
        self.assertEqual(counts["declaration"]["FP"], 1)
        self.assertEqual(counts["declaration"]["FN"], 1)
        self.assertEqual(counts["declaration"]["unresolvedNegative"], 1)
