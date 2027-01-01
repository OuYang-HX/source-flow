from unittest import TestCase

from evaluation.quality import postgres_bindings_study as study
from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from tests.test_review_contract import record

SQL = "Drawing.sql"
FACT = "sql_output_segments"
OPTIONS = study.OPTIONS


def solve(data):
    return Inspector({SQL:data}).decide(Request(SQL,0,len(data),FACT,OPTIONS))


class PostgresBindings(TestCase):
    def test_frozen_public_endpoints_and_classroom_cases(self):
        result = study.observations()
        self.assertEqual(result["priorChanges"],0)
        self.assertEqual(result["transitions"]["total"],{"exact-exact":88,"wrong-wrong":6,
                                                           "unknown-exact":5,"unknown-unknown":6})
        observed = study.classroom()
        self.assertEqual(observed,study.read(study.ROOT/"checks.json")["lessons"])
        for counts in observed.values():
            self.assertEqual(counts,dict(exact=11,protected=6))

    def test_envelope_uses_original_positions_and_never_replaces_the_snapshot(self):
        sql = ("-- 画室\nINSERT INTO pad ( /* ( */ WITH p AS "
               "(SELECT tint AS color, ')' AS note FROM tile) SELECT color FROM p /* ) */ ) ;")
        data = sql.encode()
        start,end = data.index(b"INSERT"),data.rindex(b")")+1
        v = Inspector({SQL:data})
        whole = Request(SQL,0,len(data),FACT,OPTIONS)
        statement = Request(SQL,start,end,FACT,OPTIONS)
        legacy = Request(SQL,0,len(data),FACT)
        a,b,c,d = v.decide_many((legacy,whole,statement,legacy))
        self.assertEqual([r.reason.value for r in (a,b,c,d)],["invalid_source","solved","solved","invalid_source"])
        f = c.answer["facts"][FACT]
        self.assertEqual(f["site"]["byteOffset"],dict(start=start,end=end))
        self.assertEqual(f["queryParentheses"],[data.index(b"("),end-1])
        self.assertEqual(f["site"]["line"],2)
        self.assertEqual(study.prev._text(data,f["outputs"][0]["sources"][0]["column"]),"tint")
        self.assertEqual(b.answer,v.assess(SQL,0,len(data),fact=FACT,contract=OPTIONS))
        self.assertFalse(v.decide(Request(SQL,start,end-1,FACT,OPTIONS)).answer)
        self.assertTrue(v.evaluator.source_error(SQL))
        f["outputs"].clear()
        self.assertEqual(len(v.decide(statement).answer["facts"][FACT]["outputs"]),1)

    def test_not_a_general_syntax_repair(self):
        for src in [
            b"INSERT INTO p (WITH q AS (SELECT x FROM t) SELECT x FROM q); SELECT z FROM t",
            b"CREATE TABLE p AS (WITH q AS (SELECT x FROM t) SELECT x FROM q) trailing",
            b"CREATE TABLE p AS (WITH q AS (SELECT x FROM t) SELECT x FROM q /* ) */",
            b"INSERT INTO p (WITH q AS (SELECT x FROM t) SELECT x FROM q) RETURNING x",
            b"SELECT missing.* FROM pad AS keep", b"SELECT * FROM a JOIN b",
            b"SELECT hue FROM (SELECT red FROM a) p JOIN b USING(hue)",
            b'SELECT "missing" FROM (SELECT x FROM ink) AS s',
            b'SELECT "a" FROM (SELECT ink AS "a", another AS a FROM pad) s',
        ]:
            self.assertNotEqual(solve(src).reason.value,"solved",src)

    def test_structural_merged_key_and_qualified_reference(self):
        data = b'SELECT k, a.k AS day, b."Ink" FROM a LEFT JOIN b USING(k)'
        f = solve(data).answer["facts"][FACT]
        self.assertEqual([len(o["sources"]) for o in f["outputs"]],[2,1,1])
        self.assertEqual(study.prev._text(data,f["outputs"][2]["label"]),'"Ink"')
        self.assertEqual(study.prev._text(data,f["mergedColumns"][0]["keys"][0]),"k")
        for term in ("year","month","minute","text"):
            item = solve(f"SELECT shade AS {term} FROM palette".encode())
            self.assertEqual(item.reason.value,"solved",term)

    def test_default_and_review_contract_separation(self):
        src = "SELECT hue FROM swatch JOIN panel USING (hue)"
        data = src.encode()
        self.assertNotEqual(Inspector({SQL:data}).decide(Request(SQL,0,len(data),FACT)).reason.value,"solved")
        r = review(None,{SQL:data},[record(SQL,src,src)],facts=FACT,whole_match=True,contract=OPTIONS)
        page = context_json(r)
        self.assertIn(b'"mergedColumns":1',page)
        self.assertIn(b'"references":2',page)
        self.assertNotIn(b"swatch",page)
        for c in [dict(OPTIONS,dialect="sqlite"),dict(OPTIONS,sources=True),dict(OPTIONS,extra=1)]:
            q = Request(SQL,0,len(data),FACT,c)
            self.assertEqual(Inspector({SQL:data}).decide(q).reason.value,"invalid_input")
