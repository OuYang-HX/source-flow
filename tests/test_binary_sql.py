"""Bounded floating point error over SQL projection columns."""
from copy import deepcopy
from unittest import TestCase

from jstring.review import review
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_binary_error import OPTIONS, FACT, QUEUE
from tests.test_review_contract import record

FILE = "drawing.sql"
SQL = dict(OPTIONS, selection="columns", dialect="postgresql")


class BinarySQL(TestCase):
    def check(self, sql, expected, **changes):
        src = "-- 纸上配色\n" + sql + ";"
        report = review(None, {FILE: src.encode()}, [record(FILE, src, sql)], whole_match=True,
                        facts=FACT, contract=dict(SQL, **changes))
        f = report["items"][0]["after"]["facts"][FACT]
        self.assertEqual(f["comparison"], expected, (sql, f.get("reasons")))
        self.assertEqual(bool(select(report, QUEUE)[0]), expected != "absent")
        return report, f

    def test_distinct_projections_and_shared_dependency(self):
        sql = ("WITH pigments AS (SELECT CAST(0.1 AS real) AS x) "
               "SELECT x - x AS diff, x AS tint FROM pigments")
        _, f = self.check(sql, "absent", format="binary32")
        self.assertEqual(len(f["steps"]), 2)
        self.assertEqual(f["steps"][-1]["sources"], [0, 0])
        self.assertEqual(f["owner"], f["site"])
        _, g = self.check(sql, "present", index=1, format="binary32")
        self.assertEqual(len(g["steps"]), 1)
        self.check(sql, "absent", index=1, format="binary32", tolerance="1e-6")
        self.check(sql, "unknown", index=2, format="binary32")

    def test_explicit_types_required(self):
        self.check("SELECT CAST(0.1 AS double precision) AS x", "present")
        self.check("SELECT CAST(0.125 AS double precision)", "absent")
        for sql in ("SELECT 0.1", "SELECT CAST(0.1 AS real)",
                    "SELECT CAST(0.1 AS real) + CAST(0.2 AS double precision)",
                    "SELECT CAST(NULL AS double precision)", "SELECT x FROM ext",
                    "WITH t AS (SELECT CAST(0.1 AS double precision) AS a, "
                    "CAST(0.2 AS double precision) AS A) SELECT a FROM t"):
            with self.subTest(sql=sql):
                self.check(sql, "unknown")

    def test_partial_selection_is_not_widened(self):
        sql = "SELECT CAST(0.125 AS double precision)"
        src = sql + " FROM pigments;"
        report = review(None, {FILE: src.encode()}, [record(FILE, src, sql)], whole_match=True,
                        facts=FACT, contract=SQL)
        self.assertEqual(report["items"][0]["after"]["facts"][FACT]["comparison"], "unknown")

    def test_shorthand_requires_unambiguous_binding(self):
        self.check("SELECT 0.1::real + 0.2::real", "unknown", format="binary32")
        self.check("SELECT (0.1::real) + (0.2::real)", "present", format="binary32")

    def test_retagged_dialect_cannot_remove_an_observation(self):
        report, f = self.check("SELECT CAST(0.5 AS real)", "absent", format="binary32")
        clone, changed = deepcopy((report, f))
        changed["dialect"] = "other"
        changed["evidenceTag"] = digest({k: v for k, v in changed.items() if k != "evidenceTag"})
        self.assertTrue(select(clone, QUEUE)[0])
        self.assertFalse(select(report, QUEUE)[0])
