"""Finite choices over one drawing row, using complete SQL statement captures."""
from copy import deepcopy
from unittest import TestCase

from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_review_contract import record

FILE, FACT, QUEUE = "card.sql", "argument_policy", "argument-policy"
OPTIONS = dict(model="finite-choices", domains=[[0, 1, 2], [0, 1]], inputMask=1,
               outputMask=1, selection="columns", entry="src", allowedTuples=[[0], [1]])
SOURCE = " FROM lesson AS src(u,p)"
BASE = "SELECT u,p" + SOURCE


class ChoiceColumns(TestCase):
    def check(self, sql, expected, **opts):
        src = sql + ";"
        page = review(None, {FILE: src.encode()}, [record(FILE, src, sql)], whole_match=True,
                      facts=FACT, contract=dict(OPTIONS, **opts))
        f = page["items"][0]["after"]["facts"][FACT]
        self.assertEqual(f["comparison"], expected, f.get("reasons"))
        self.assertEqual(bool(select(page, QUEUE)[0]), expected != "absent")
        return page, f

    def test_where_leaves_one_comparable_pair(self):
        _, f = self.check(BASE + " WHERE u * (u - 2) = p", "present")
        self.assertEqual(f["classes"], [0, None, None, None, 1, None])
        self.assertEqual(f["changeWitness"], [0, 4])
        self.assertEqual(f["policyWitness"], [0, 4])
        self.assertIsNotNone(f["reachWitness"])

    def test_reach_without_value_change(self):
        _, f = self.check(BASE + " WHERE u = p", "absent", allowedTuples=[])
        self.assertEqual(f["classes"], [0, None, None, 1, None, None])
        self.assertIsNotNone(f["reachWitness"])
        self.assertIsNone(f["changeWitness"])
        self.assertIsNone(f["policyWitness"])

    def test_reordered_columns_and_case(self):
        sql = ("WITH tile AS (SELECT p AS rim, u AS hue" + SOURCE + ") "
               "SELECT CASE WHEN t.hue > 0 THEN 1 ELSE 0 END, t.rim FROM tile AS t")
        _, f = self.check(sql, "absent")
        self.assertEqual(f["classes"], [0, 0, 1, 1, 1, 1])
        self.assertEqual(f["admitted"], [0, 1])
        self.assertIsNotNone(f["changeWitness"])
        self.assertIsNone(f["policyWitness"])

    def test_derived_heading_and_tuple_policy(self):
        sql = "SELECT d.tint,d.rim FROM (SELECT p,u" + SOURCE + ") AS d(rim,tint)"
        _, f = self.check(sql, "present", outputMask=3, allowedTuples=[[2, 0], [0, 0], [1, 1]])
        self.assertEqual(f["classes"], list(range(6)))
        self.assertEqual(f["admitted"], [0, 3, 4])
        self.check(sql, "absent", outputMask=2, allowedTuples=[])

    def test_uncertain_queries_stay_selected(self):
        for sql in ("SELECT NULL" + SOURCE, "SELECT mix(u)" + SOURCE,
                    BASE + " JOIN brush AS b ON src.p = b.tip",
                    "SELECT tint FROM lesson AS src(tint,tint)",
                    "SELECT CASE WHEN u > 0 THEN p END" + SOURCE,
                    "SELECT d.u FROM (" + BASE + " WHERE p = 1) AS d",
                    BASE + " WHERE u > 2"):
            with self.subTest(sql=sql):
                self.check(sql, "unknown")

    def test_private_labels_and_inconsistent_proof(self):
        page, f = self.check("SELECT p + 6193 AS ochreband" + SOURCE, "absent")
        summary = context_json(page, queue=QUEUE)
        for atom in (b"ochreband", b"lesson", b"6193", b"6194"):
            self.assertNotIn(atom, summary)
        for edit in (dict(classes=[0, 1]), dict(admitted=[4]), dict(changeWitness=[0, 1])):
            altered, proof = deepcopy((page, f))
            proof.update(edit)
            proof["evidenceTag"] = digest({k: v for k, v in proof.items() if k != "evidenceTag"})
            self.assertTrue(select(altered, QUEUE)[0])
        self.assertFalse(select(page, QUEUE)[0])
