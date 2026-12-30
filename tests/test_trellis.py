"""Study invariants, checked without the registered questions."""
from unittest import TestCase

from jstring import Inspector, Request

from evaluation.quality import trellis_probe as study


class TrellisTests(TestCase):
    def test_argument_location_independent_of_outer_call(self):
        c = dict(id="point", language="python", file="draw.py", source="def f(n): return draw(n+3,8)\n")
        c["start"] = c["source"].index("n+3")
        c["end"] = c["start"] + 3
        options = study.OPTIONS["sprig"]
        query = Request(c["file"], c["start"], c["end"], study.FACT, options)
        row = Inspector({c["file"]: c["source"]}).decide(query).to_dict()
        self.assertEqual(study.components(c, row),
                         dict(expected="parameter-component", leaves=[[6, 7], [c["end"]-1, c["end"]]]))
        row["answer"]["facts"][study.FACT]["nodes"][0]["edges"][0]["to"] = 0
        with self.assertRaisesRegex(ValueError, "invalid graph"):
            study.components(c, row)

    def test_no_values_or_answers_in_timed_jobs(self):
        data = dict(id="plain", language="python", file="draw.py", source="7", start=0, end=1,
                    expected="literal-only", leaves=[[0, 1]])
        self.assertEqual(set(study.job("sprig", data)), {"id", "file", "source", "start", "end"})
        r = dict(source="SELECT 7;", start=7, end=8, value=7)
        c = dict(id="plain", file="drawing.sql", language="sql", before=r, after=r, expected="equal")
        job = study.job("frieze", c)
        self.assertNotIn("expected", job)
        for side in study.SIDES:
            self.assertNotIn("value", job[side])

    def test_all_groups_and_selectors(self):
        self.assertEqual(study.rules("vine"), study.axis.RULES)
        self.assertEqual(study.rules("frieze")["expression-sql"], "term")
        self.assertEqual(len(study.rules("sprig")), 50)
        with self.assertRaises(ValueError):
            study.rules("another")

    def test_score_an_incomplete_or_unpaired_result(self):
        c = dict(file="a.py", language="python", before=dict(start=2, end=5), after=dict(start=2, end=5))
        point = dict(byteOffset=dict(start=2, end=5), facts=dict(state=dict(complete=False)))
        report = dict(items=[dict(before=point, after=point)])
        self.assertEqual(study._paired(c, report), dict(sent=True, outcome="unknown"))
        self.assertEqual(study._paired(c, dict(items=[])), dict(sent=True, outcome="unpaired"))
