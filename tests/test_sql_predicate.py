"""Source-only checks of SQL UNKNOWN, explicit axes and snapshot isolation."""
from collections import Counter
from dataclasses import replace
import json
import unittest

from evaluation.quality import sql_predicate as oracle
from jstring import Inspector
from jstring.sql_predicate import SqlPredicateContract, describe
from jstring.structure import enclosing


def _make(marked, axes, *, view=None):
    row = oracle._case("control", marked, axes)
    files = {oracle.FILE: row["source"]}
    snap = Inspector(files) if view is None else view.updated(files)
    ev = snap.evaluator
    node = ev.exact_node(oracle.FILE, **row["selection"])
    if node is None:
        raise AssertionError("expected an exact selection")
    columns = tuple((ev.exact_node(oracle.FILE, c["start"], c["end"]), tuple(c["values"])) for c in row["columns"])
    args = snap._ensure_flow(), oracle.FILE, node, snap._unit(enclosing(node), "sql")
    return snap, args, SqlPredicateContract(oracle.FILE, node, columns)


def _fact(marked, values=(2, None, 0)):
    _, args, contract = _make(marked, (("x", values),))
    return describe(*args, contract=contract)


class SqlPredicateTests(unittest.TestCase):
    def assertWithheld(self, result):
        self.assertFalse(result["complete"])
        self.assertTrue(result["reasons"])
        self.assertEqual(result["status"], "unknown")
        self.assertEqual(result["verdict"], "unknown")
        self.assertEqual(result["columns"], [])
        for key in ("trueBits", "falseBits", "unknownBits", "trueWitness", "falseWitness",
                    "unknownWitness", "counts", "inputs", "passed", "clause"):
            self.assertIsNone(result[key])

    def test_preregistered_witnesses(self):
        rows = oracle.inventory()["rows"]
        totals = Counter()
        for i, row in enumerate(rows):
            with self.subTest(i=i, family=row["family"]):
                outcome, _, _ = oracle._one(row, "module")
                totals[outcome["grade"]] += 1
                self.assertEqual(outcome["grade"], "withheld" if row["expected"] is None else "exact", outcome)
                fact = outcome["answer"]
                if not fact["complete"]:
                    self.assertWithheld(fact)
                    continue
                self.assertEqual(sum(fact["counts"].values()), fact["inputs"])
                masks = (fact["trueBits"], fact["falseBits"], fact["unknownBits"])
                self.assertTrue(all(bits.count("1") == 1 for bits in zip(*masks, strict=True)))
        self.assertEqual(totals, {"exact": 63, "withheld": 40})

    def test_null_truth_is_an_exact_result(self):
        answer = _fact("SELECT * FROM tile WHERE «§x|tint§ = NULL»;")
        self.assertEqual(answer["verdict"], "always-unknown")
        self.assertEqual(answer["status"], "exact")
        self.assertTrue(answer["complete"])
        self.assertEqual(answer["unknownBits"], "111")
        self.assertEqual(answer["counts"], {"true": 0, "false": 0, "unknown": 3})
        self.assertEqual(answer["unknownWitness"], [2])
        self.assertEqual(answer["passed"], 0)
        self.assertIsNone(answer["trueWitness"])
        self.assertIsNone(answer["falseWitness"])
        lone = _fact("SELECT «§x|w§ >= 2» FROM tile;", (None,))
        self.assertEqual(lone["unknownWitness"], [None])
        self.assertIsNone(lone["passed"])

    def test_membership_and_negation_share_sql_unknown(self):
        left = _fact("SELECT * FROM tile WHERE «§x|tone§ IN (3, 2, NULL, 2)»;")
        right = _fact("SELECT * FROM tile WHERE «NOT tone IN (3, §x|tone§, NULL)»;")
        self.assertEqual(left["trueBits"], "100")
        self.assertEqual(left["unknownBits"], "011")
        self.assertEqual(right["falseBits"], "101")
        self.assertEqual(right["unknownBits"], "010")
        explicit = _fact("SELECT * FROM tile WHERE «§x|tone§ NOT IN (3, 2, NULL, 2)»;")
        self.assertEqual(explicit["unknownBits"], left["unknownBits"])
        self.assertEqual(explicit["falseBits"], left["trueBits"])
        self.assertEqual(explicit["passed"], 0)

    def test_original_order_and_condition_precedence(self):
        query = 'SELECT * FROM swatch p «WHERE NOT p.§x|x§ = 0 OR y IS NULL AND §y|Y§ = 2 IS NOT TRUE»;'
        _, args, contract = _make(query, (("y", (None, 2)), ("x", (0, 3, None))))
        result = describe(*args, contract=contract)
        self.assertEqual(result["trueBits"], "111010")
        self.assertEqual(result["falseBits"], "000100")
        self.assertEqual(result["unknownBits"], "000001")
        self.assertEqual(result["trueWitness"], [None, 0])
        self.assertEqual(result["falseWitness"], [2, 0])
        self.assertEqual(result["unknownWitness"], [2, None])
        self.assertEqual(result["passed"], 4)
        self.assertEqual([column["values"] for column in result["columns"]], [[None, 2], [0, 3, None]])

    def test_quoted_names_and_keyword_literals(self):
        result = _fact('SELECT * FROM card q WHERE «q.§x|"true"§ = 0 OR "true" IS NULL»;')
        self.assertEqual(result["trueBits"], "011")
        for sql in ('SELECT * FROM card q WHERE «q.§x|"True"§ = 0 OR "true" IS NULL»;',
                    'SELECT * FROM card AS q WHERE «card.§x|w§ = 2»;',
                    'SELECT * FROM card q WHERE «§x|w§ = FALSE»;',
                    'SELECT * FROM card q WHERE «§x|w§ OR NULL»;'):
            with self.subTest(sql=sql):
                self.assertWithheld(_fact(sql))
        all_null = _fact('SELECT * FROM card WHERE «§x|w§ IS TRUE»;', (None,))
        self.assertWithheld(all_null)

    def test_axis_identity_and_snapshot_must_match(self):
        sql = "SELECT * FROM tile «WHERE §x|size§ = 2»;"
        old, args, contract = _make(sql, (("x", (None, 2)),))
        _, new, changed = _make(sql.replace("= 2", "= 3"), (("x", (None, 2)),), view=old)
        self.assertEqual(describe(*args, contract=contract)["passed"], 1)
        self.assertEqual(describe(*new, contract=changed)["passed"], 0)
        for wrong in (None, {}, changed, replace(contract, file="other.sql"),
                      replace(contract, columns=changed.columns), replace(contract, node=changed.node)):
            self.assertWithheld(describe(*args, contract=wrong))
        self.assertWithheld(describe(*args[:3], new[3], contract=contract))
        self.assertWithheld(describe(*new, contract=contract))
        self.assertEqual(describe(*args, contract=contract)["passed"], 1)

    def test_nontuple_axes_and_out_of_range_values(self):
        _, args, contract = _make("SELECT * FROM t WHERE «§x|n§=0»;", (("x", (0,)),))
        slot = contract.columns[0][0]
        for invalid in ([], [(slot, (0,))], ((slot, []),), ((slot, ([],)),), ((slot, (False, 0)),),
                        ((slot, (32768,)),), ((slot, (0.0,)),), ((slot, (None, None)),), ((slot,),)):
            self.assertWithheld(describe(*args, contract=replace(contract, columns=invalid)))
        self.assertWithheld(describe(*args))

    def test_no_source_and_no_shared_mutable_result(self):
        sql = "SELECT * FROM teaching_palette «WHERE §x|shade_481§ <> 31337»;"
        _, args, contract = _make(sql, (("x", (8, 4, None)),))
        answer = describe(*args, contract=contract)
        for source in ("teaching_palette", "shade_481", "31337"):
            self.assertNotIn(source, json.dumps(answer))
            self.assertNotIn(source, repr(contract))
        answer["columns"][0]["values"].clear()
        answer["counts"].clear()
        answer["unknownWitness"].clear()
        again = describe(*args, contract=contract)
        self.assertEqual(again["columns"][0]["values"], [8, 4, None])
        self.assertEqual(again["counts"]["true"], 2)
        self.assertEqual(again["unknownWitness"], [None])

    def test_budget_edges(self):
        many = ",".join(map(str, range(64)))
        answer = _fact("SELECT * FROM paper WHERE «§x|k§ IN (" + many + ")»;", tuple(range(256)))
        self.assertTrue(answer["complete"], answer)
        self.assertEqual(answer["counts"], {"true": 64, "false": 192, "unknown": 0})
        self.assertWithheld(_fact("SELECT * FROM paper WHERE «§x|k§ IN (" + many + ",71)»;"))
        self.assertWithheld(_fact("SELECT * FROM paper WHERE «§x|k§ IS NULL»;", tuple(range(257))))


if __name__ == "__main__":
    unittest.main()
