"""Neutral, source-only SELECT output tests. No database or SQL execution."""
import json
import unittest
from collections import Counter

from evaluation.quality import projection_names as oracle
from jstring import Inspector
from jstring.projection_names import describe
from jstring.structure import enclosing


_FILE = "Palette.sql"


def _prepare(sql, start=0, token="SELECT"):
    view = Inspector({_FILE: sql})
    node = view.evaluator.exact_node(_FILE, start, start + len(token.encode()))
    if node is None:
        raise AssertionError("test needs an exact SQL selection")
    return view._ensure_flow(), _FILE, node, view._unit(enclosing(node), "sql")


def _text(sql, position):
    span = position["byteOffset"]
    return sql.encode()[span["start"]:span["end"]].decode()


class ProjectionNamesTests(unittest.TestCase):
    def test_independent_inventory(self):
        examples = oracle.inventory()["examples"]
        self.assertEqual(len(examples), 64)
        counts = Counter()
        for row in examples:
            with self.subTest(family=row["family"], site=row["site"]):
                result, _, _ = oracle._one(row, False)
                grade = result["grade"]
                counts[grade] += 1
                if grade == "loader-rejected":
                    # Failed parses remain misses, even for protection cases.
                    self.assertIn(row["family"], {"quoting", "dialect"})
                    continue
                self.assertIn(grade, {"duplicate", "unique", "partial-duplicate",
                                      "partial-unknown", "withheld"}, result)
        self.assertGreaterEqual(counts["duplicate"], 27)
        self.assertEqual(counts["unique"], 17)
        self.assertGreaterEqual(counts["withheld"], 8)
        self.assertEqual(counts["partial-unknown"] + counts["partial-duplicate"], 8)

    def test_expression_bytes_and_names_are_independent(self):
        sql = "SELECT p.r, q.r, p.r AS shade, p.r AS R FROM tile p, tile q;"
        result = describe(*_prepare(sql))
        self.assertTrue(result["complete"])
        self.assertEqual(result["expressionGroups"], [[1, 3, 4]])
        self.assertEqual(result["groups"], [dict(ordinals=[1, 2, 4], aliases=[4], sameExpressionBytes=False)])
        self.assertEqual([_text(sql, item["label"]) for item in result["items"]], ["r", "r", "shade", "R"])
        self.assertEqual([item["via"] for item in result["items"]], ["column", "column", "alias", "alias"])

    def test_modifiers_do_not_move_expression_evidence(self):
        for value in ("p.r", "(p.r)", "p.r + 1", "2 * 3", "COUNT(*)"):
            for modifier in ("ALL", "DISTINCT"):
                with self.subTest(value=value, modifier=modifier):
                    term = value + " AS shade"
                    sql = "SELECT " + modifier + " /* palette */\n " + term + ", " + term + " FROM tile p;"
                    fact = describe(*_prepare(sql))
                    self.assertEqual(fact["expressionGroups"], [[1, 2]], fact)
                    self.assertTrue(fact["groups"][0]["sameExpressionBytes"])
                    for item in fact["items"]:
                        self.assertEqual(_text(sql, item["projection"]), term)
                        self.assertEqual(_text(sql, item["value"]), value)
                        self.assertEqual(item["projection"]["line"], 2)
        sql = "SELECT ALL p.r, r FROM tile p;"
        self.assertEqual(describe(*_prepare(sql))["groups"][0]["aliases"], [])

    def test_unsupported_syntax_withholds_every_group(self):
        for sql in ("SELECT DISTINCT ON (h) h, h FROM tile;",
                    "SELECT ALL ALL h AS a, h AS a FROM tile;",
                    "SELECT 1 AS a, ALL h AS a FROM tile;",
                    "SELECT * AS x, x FROM tile;",
                    "SELECT \x60w\x60 AS x, x FROM tile;"):
            with self.subTest(sql=sql):
                fact = describe(*_prepare(sql))
                self.assertFalse(fact["complete"])
                self.assertEqual(fact["status"], "unknown")
                self.assertTrue(fact["reasons"])
                self.assertEqual((fact["items"], fact["groups"], fact["expressionGroups"]), ([], [], []))

    def test_unknown_width_preserves_proven_groups(self):
        sql = "SELECT p.*, p.r, 1 AS R, 2+3, 1 AS height FROM tile p;"
        fact = describe(*_prepare(sql))
        self.assertFalse(fact["complete"])
        self.assertEqual(fact["status"], "duplicate")
        self.assertEqual(fact["groups"], [dict(ordinals=[2, 3], aliases=[3], sameExpressionBytes=False)])
        self.assertEqual(fact["expressionGroups"], [[3, 5]])
        for i in (0, 3):
            self.assertIsNone(fact["items"][i]["label"])
        self.assertEqual(len(fact["reasons"]), 2)
        for fragment in ("p.*", "*", "r + 1", "COUNT(*)"):
            with self.subTest(fragment=fragment):
                fact = describe(*_prepare("SELECT " + fragment + ", 3 AS r FROM tile p;"))
                self.assertEqual(fact["status"], "unknown")
                self.assertFalse(fact["complete"])

    def test_exact_utf8_boundary_keeps_whole_characters(self):
        for width in (59, 60, 61, 62):
            prefix = "n" * width
            sql = 'SELECT 7 AS "' + prefix + '🌐", 3 AS ' + prefix + ';'
            with self.subTest(width=width):
                fact = describe(*_prepare(sql))
                self.assertEqual(fact["status"], "duplicate" if width > 59 else "unique")
                self.assertIs(fact["items"][0]["truncated"], width > 59)
                self.assertIs(fact["items"][1]["truncated"], False)
                self.assertEqual(_text(sql, fact["items"][0]["label"]), '"' + prefix + '🌐"')

    def test_selected_scope_and_detached_evidence(self):
        sql = "SELECT 9 AS opacity FROM (SELECT 8 AS level, 6 AS LEVEL) swatch;"
        outer = _prepare(sql, token="SELECT 9 AS opacity")
        inner = _prepare(sql, start=sql.index("SELECT", 1))
        self.assertEqual(describe(*outer)["status"], "unique")
        self.assertEqual(describe(*inner)["status"], "duplicate")
        result = describe(*inner)
        for text in ("opacity", "swatch", "level", "LEVEL"):
            self.assertNotIn(text, json.dumps(result))
        result["items"].clear()
        result["groups"][0]["ordinals"].clear()
        self.assertEqual(describe(*inner)["groups"][0]["ordinals"], [1, 2])
        other = _prepare(sql)
        for args in (outer[:2] + other[2:], (*outer[:3], other[3]),
                     (outer[0], "Other.sql", outer[2], outer[3]), (*outer[:2], None, outer[3])):
            fact = describe(*args)
            self.assertFalse(fact["complete"])
            self.assertEqual(fact["items"], [])
            self.assertEqual(fact["groups"], [])

    def test_inclusive_budget(self):
        sql = "SELECT " + ", ".join(["r"] * 128) + " FROM tile;"
        answer = describe(*_prepare(sql))
        self.assertTrue(answer["complete"])
        self.assertEqual(answer["groups"][0]["ordinals"], list(range(1, 129)))
        self.assertEqual(len(answer["expressionGroups"]), 1)
        padded = sql + " " * (32768 - len(sql))
        self.assertTrue(describe(*_prepare(padded))["complete"])
        self.assertFalse(describe(*_prepare(padded + " "))["complete"])

    def test_scoring_separates_wrong_evidence_and_incomplete_answers(self):
        row = oracle.inventory()["examples"][0]
        item, _, _ = oracle._one(row, False)
        self.assertEqual(item["grade"], "duplicate")
        answer = item["answer"][oracle.FACT]
        answer["items"][0]["label"]["byteOffset"]["start"] += 1
        self.assertEqual(oracle._grade(row, {oracle.FACT: answer}), "wrong-evidence")
        answer.update(complete=False, reasons=["unknown"], status="unknown", items=[], groups=[], assumptions=[])
        self.assertEqual(oracle._grade(row, {oracle.FACT: answer}), "unresolved")
        answer.update(complete=True, reasons=[], status="unique")
        protected = oracle.inventory()["examples"][-1]
        self.assertEqual(oracle._grade(protected, {oracle.FACT: answer}), "overclaim")


if __name__ == "__main__":
    unittest.main()
