"""Small synthetic accounting fixtures only."""
from hashlib import sha256
import json
import unittest

from evaluation.quality.lesson_scores import grade, _DIRECT, _ABSENT, _INELIGIBLE


def fixture():
    groups, records, actions, rules = [], [], {}, []
    for code in sorted(_DIRECT | _ABSENT | _INELIGIBLE):
        ok = code not in _INELIGIBLE
        tag = str(code)
        if code in _DIRECT:
            rules.append(dict(id=tag, cwe=code))
        spans = [[10, 20], [25, 40], [50, 60]]
        methods = [dict(name=name, label=label, start_byte=a, end_byte=b)
                   for (a, b), name, label in zip(spans, "ABC", [True, False, None])]
        rows = []
        for offset in range(2 if code == 193 else 1):
            number = 10 * code + offset
            rows.append(dict(number=number, family=None, variant="03" if offset else "01",
                             files=[dict(methods=methods)]))
            if not ok:
                continue
            hits = None if code in _ABSENT else []
            votes = None if code in _ABSENT else []
            if offset:
                hits = [dict(start_byte=a, end_byte=b, method_index=i, rule_id=tag)
                        for a, b, i in [(10, 20, 0), (26, 27, 1), (27, 28, 1),
                                        (50, 55, 2), (65, 70, None)]]
                votes = ["exclude", "unknown", "retain", "unknown", "unknown"]
            records.append(dict(number=number, cwe=code, hits=hits, declarations=spans))
            actions[str(number)] = votes
        n = len(rows)
        groups.append(dict(cwe=code, cases=rows, eligible=ok, reasons={} if ok else {"other": n},
                           counts=dict(cases=n, positive=n, negative=n, unlabeled=n)))
    reg = dict(sard=111, groups=groups, archive_sha256="test")
    raw = (json.dumps(reg, sort_keys=True, indent=2) + "\n").encode()
    cap = dict(archive_sha256="test", registration_sha256=sha256(raw).hexdigest(),
               rules=rules, cases=records, file_count=len(records), marker_count=len(records),
               no_direct_rule=sorted(_ABSENT))
    return reg, cap, actions


class TestLessonScores(unittest.TestCase):
    def test_denominators(self):
        report = grade(*fixture())
        json.dumps(report)
        self.assertEqual(len(report["by_cwe"]), 15)
        self.assertEqual(report["overall"]["all"]["methods"], 32)
        self.assertEqual(report["overall"]["held"]["methods"], 30)
        self.assertEqual(report["overall"]["calibration"]["methods"], 2)
        self.assertTrue(report["by_cwe"]["252"]["calibration"]["empty"])
        self.assertEqual(report["cases"][0]["family"], "<missing>")
        self.assertEqual(report["no_direct_rule"]["253"]["counts"]["negative"], 1)
        self.assertEqual(report["ineligible"]["398"]["reasons"], {"other": 1})

    def test_policies(self):
        views = grade(*fixture())["by_cwe"]["193"]
        total = views["all"]
        self.assertEqual(total["direct"]["syntax"], dict(fp=1, tp=1, fn=1, tn=1))
        self.assertEqual(total["direct"]["combined"], dict(fp=1, tp=0, fn=2, tn=1))
        self.assertEqual(total["fallback"]["combined"], dict(fp=2, tp=1, fn=1, tn=0))
        self.assertEqual(total["fallback"]["fn_delta"], 1)
        self.assertEqual(total["unknown_methods"], 1)
        self.assertEqual(total["unknown_sites"], 1)
        self.assertEqual(total["audit"]["unowned_unknown"], 1)
        self.assertEqual(total["audit"]["unlabeled_unknown"], 1)
        self.assertEqual(views["held"]["zero_hit_methods"], 2)

    def test_reject(self):
        for change in (lambda h, d: h[0].update(method_index=None),
                       lambda h, d: h[-1].update(method_index=0),
                       lambda h, d: h[0].update(method_index=False),
                       lambda h, d: h[1].update(h[0]),
                       lambda h, d: d["1931"].pop(),
                       lambda h, d: d.update({"2530": []}),
                       lambda h, d: d.pop("1930"),
                       lambda h, d: d["1931"].__setitem__(1, "other")):
            reg, cap, actions = fixture()
            change(cap["cases"][1]["hits"], actions)
            with self.assertRaises(ValueError):
                grade(reg, cap, actions)


if __name__ == "__main__":
    unittest.main()
