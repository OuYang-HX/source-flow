"""Only the hand labels and scoring logic. No parser or analysis dependency."""
from collections import Counter
from copy import deepcopy
import unittest

from evaluation.quality import native_sources as panel


def _reply(case):
    paths = deepcopy(case["paths"])
    if case["truncated"]:
        paths = paths[:1]
    for path in paths:
        path["reasons"] = [] if path["complete"] else ["open route"]
    return dict(kind="argument-sources", scope="snapshot-resolved-positional", paths=paths,
                reasons=[] if case["complete"] else ["open answer"],
                **{k: case[k] for k in ("complete", "truncated", "unresolvedSites", "indexUsed")})


class NativeRouteScoringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dev = panel.inventory()
        cls.samples = {r["family"]: r for r in cls.dev["rows"] if r["lang"] == "c"}

    def test_ideal_answers(self):
        scores = Counter()
        for case in self.dev["rows"]:
            fact = _reply(case)
            fact["paths"].reverse()
            grade = panel.score(case, fact)
            scores[grade["mark"]] += 1
            self.assertEqual(grade["routes"]["extra"], 0)
        self.assertEqual(scores, {"closed": 34, "open": 24, "bounded": 4, "unsupported": 4})
        self.assertEqual(sum(len(r["paths"]) for r in self.dev["rows"]), 88)

    def test_equal_values_at_different_sites(self):
        case = self.samples["repeated-site-values"]
        fact = _reply(case)
        fact["paths"][1] = deepcopy(fact["paths"][0])
        grade = panel.score(case, fact)
        self.assertEqual(grade["mark"], "different")
        self.assertEqual(grade["leaves"], dict(total=3, hit=2, extra=1, missed=1))
        self.assertEqual(grade["routes"], dict(total=3, hit=2, extra=1, missed=1))
        self.assertEqual(grade["edges"], dict(total=3, hit=2, extra=0, missed=1))

    def test_order_and_full_sites(self):
        case = self.samples["positional-transfer"]
        fact = _reply(case)
        fact["paths"][0]["steps"].reverse()
        grade = panel.score(case, fact)
        self.assertEqual(grade["routes"]["hit"], 0)
        self.assertEqual(grade["edges"]["hit"], 2)
        self.assertEqual(grade["prefixes"]["hit"], 0)
        fact = _reply(case)
        fact["paths"][0]["steps"][1]["definition"]["line"] += 1
        self.assertEqual(panel.score(case, fact)["mark"], "different")
        fact = _reply(case)
        fact["paths"][0]["terminal"]["literalKind"] = "float"
        self.assertEqual(panel.score(case, fact)["leaves"]["hit"], 0)

    def test_incomplete_alternatives_and_call_results(self):
        case = self.samples["nested-sum"]
        fact = _reply(case)
        fact["paths"][0]["complete"] = True
        self.assertEqual(panel.score(case, fact)["mark"], "malformed")
        fact["paths"][0]["reasons"] = []
        self.assertEqual(panel.score(case, fact)["mark"], "different")
        fact.update(complete=True, reasons=[])
        self.assertEqual(panel.score(case, fact)["mark"], "overclaim")
        case = self.samples["choice"]
        fact = _reply(case)
        fact["paths"][0]["steps"][-1]["index"] = 1
        self.assertEqual(panel.score(case, fact)["routes"]["missed"], 1)
        case = self.samples["opaque-bound"]
        fact = _reply(case)
        del fact["paths"][0]["terminal"]["target"]
        self.assertEqual(panel.score(case, fact)["mark"], "different")
        case = self.samples["opaque-missing"]
        fact = _reply(case)
        fact["unresolvedSites"] = False
        self.assertEqual(panel.score(case, fact)["mark"], "boundary")

    def test_budget_and_unaligned(self):
        case = self.samples["seven-calls"]
        fact = _reply(case)
        grade = panel.score(case, fact)
        self.assertEqual(grade["mark"], "bounded")
        self.assertEqual(grade["routes"]["missed"], 1)
        self.assertEqual(grade["edges"]["missed"], 7)
        fact["paths"].clear()
        self.assertEqual(panel.score(case, fact)["mark"], "wrong-limit")
        fact["truncated"] = False
        self.assertEqual(panel.score(case, fact)["mark"], "boundary")
        self.assertEqual(panel.score(case, None)["mark"], "unaligned")
        self.assertEqual(panel.score(case, None)["routes"]["missed"], 2)
        self.assertEqual(panel.score(case, {"paths": [{}]})["mark"], "malformed")

    def test_old_query_only_compares_edges(self):
        case = self.samples["second-slot-read"]
        call = case["paths"][0]["steps"][0]
        edge = dict(callerFile=call["call"]["file"], calleeFile=call["formal"]["file"],
                    parameterByteOffset=call["formal"]["byteOffset"], callByteOffset=call["call"]["byteOffset"],
                    argumentByteOffset=call["argument"]["byteOffset"], parameterIndex=1)
        fact = dict(kind="parameter-callers", scope="snapshot-direct", complete=True, reasons=[],
                    edges=[edge, deepcopy(edge)])
        grade = panel.score(case, fact, legacy=True)
        self.assertEqual(grade["mark"], "edge-agreement")
        self.assertNotIn("routes", grade)
        edge["parameterIndex"] = 0
        self.assertEqual(panel.score(case, fact, legacy=True)["edges"]["extra"], 1)


if __name__ == "__main__":
    unittest.main()
