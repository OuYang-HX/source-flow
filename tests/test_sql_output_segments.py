"""Only the segment interface tolerates unknown projection widths."""
import json
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from tests.test_review_contract import record
from tests.test_sql_lineage import FILE, ask


FACT = "sql_output_segments"


def operate(sql):
    source = sql.encode()
    return Inspector({FILE:source}).decide(Request(FILE, 0, len(source), FACT))


class SegmentOutput(TestCase):
    def check(self, sql, expected, width=True):
        raw = sql.encode()
        decision = operate(sql)
        self.assertEqual(decision.reason.value, "solved", decision.diagnostics)
        result = decision.answer["facts"][FACT]
        def token(p):
            span = p["byteOffset"]
            return raw[span["start"]:span["end"]].decode()
        self.assertIs(result["widthKnown"], width)
        self.assertEqual([(o["kind"],token(o["label"]),
                           {(token(p["table"]),token(p["column"])) for p in o["sources"]})
                          for o in result["outputs"]], expected)
        return result

    def test_opaque_and_named_outputs_have_separate_roles(self):
        src = "SELECT p.*, p.dye * 2, p.dye AS hue, COUNT(*) OVER () AS n FROM studio.palette p"
        answer = self.check(src, [
            ("wildcard", "*", {("studio.palette","*")}),
            ("expression", "p.dye * 2", {("studio.palette","dye")}),
            ("named", "hue", {("studio.palette","dye")}), ("named", "n", set())], False)
        self.assertEqual(answer["outputs"][-1]["rowSets"][0]["kind"], "count-all")
        self.assertNotIn("palette", json.dumps(answer))
        self.assertEqual(ask(src)["reason"], "unsupported")
        p = review(None, {FILE:src.encode()}, [record(FILE,src,src)], facts=FACT, whole_match=True)
        page = json.loads(context_json(p))
        summary = page["items"][0]["after"]["facts"][FACT]
        self.assertEqual((summary["segments"],summary["wildcards"],summary["rowSets"],
                          summary["expressions"],summary["references"]), (4,1,1,1,2))

    def test_known_heading_and_forwarded_mixed_heading(self):
        src = ("WITH a AS (SELECT red AS hue FROM ink), b AS (SELECT x.*, a.* FROM pad x, a) "
               "SELECT b.* FROM b")
        self.check(src,[("wildcard","*",{("pad","*")}), ("named","hue",{("ink","red")})],False)
        src = "SELECT b.hue FROM (SELECT * FROM paper) b"
        self.check(src,[("named","hue",{("paper","hue")})])

    def test_scalar_and_materialized_target(self):
        src = "CREATE TABLE studio.pad AS SELECT (SELECT MAX(hue) FROM ink) AS shade FROM outline"
        result = self.check(src,[("named","shade",{("ink","hue")})])
        span = result["target"]["byteOffset"]
        self.assertEqual(src[span["start"]:span["end"]], "studio.pad")
        src = "SELECT x + y AS cover FROM (SELECT x FROM p) a, (SELECT y FROM q) b"
        self.check(src,[("named","cover",{("p","x"),("q","y")})])

    def test_unknown_width_blocks_ordinal_inference(self):
        for src in ("SELECT *", "SELECT * FROM p UNION SELECT x FROM q",
                    "SELECT x FROM p UNION SELECT * FROM q",
                    "INSERT INTO pad(a,b) SELECT *, shade FROM ink",
                    "WITH a AS (SELECT *, shade FROM ink) SELECT a.shade FROM a",
                    "SELECT (SELECT * FROM ink) AS h FROM pad",
                    "SELECT (SELECT pad.paper FROM ink) AS h FROM pad",
                    "SELECT shade FROM ink, paper",
                    "CREATE TABLE pad AS SELECT x FROM ink WITH NO DATA"):
            with self.subTest(src=src):
                self.assertIn(operate(src).reason.value, ("unsupported","invalid_source"))
