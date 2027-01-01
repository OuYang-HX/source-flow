from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select
from tests.test_argument_dependency import FACT, QUEUE


FILE = "sheet.sql"
PREFIX = "WITH src (x,y,z) AS (SELECT ink, tone, tag FROM drawing)"
COLUMNS = PREFIX + ", layer (paint,code) AS (SELECT p.z,p.x+p.y FROM src AS p) SELECT l.paint, 3+l.code FROM layer AS l"
DIRECT = "SELECT p.y, p.x * 2 FROM colors AS p(x,y)"
OPTS = dict(entry="src", selection="columns", inputMask=1, outputMask=1)


def ask(sql, prefix="", tail=";", **options):
    a = len(prefix.encode())
    req = Request(FILE, a, a+len(sql.encode()), FACT, dict(OPTS, **options))
    return Inspector({FILE: prefix + sql + tail}).decide(req).to_dict()


def fact(sql, **options):
    return ask(sql, **options)["answer"]["facts"][FACT]


class SQLColumns(TestCase):
    def test_chain_and_selected_terms(self):
        f = fact(COLUMNS, outputMask=3)
        self.assertEqual(f["dependencies"], [4, 3], f)
        self.assertEqual(fact(COLUMNS, entry="SRC")["comparison"], "absent")
        self.assertEqual(fact(COLUMNS, outputMask=2)["comparison"], "present")
        sql = PREFIX+" SELECT q.paint, q.code FROM (SELECT z AS paint, x+y AS code FROM src) q"
        self.assertEqual(fact(sql, outputMask=3)["dependencies"], [4, 3])
        self.assertEqual(fact(sql.replace("x+y", "(x - x)"), outputMask=2)["dependencies"], [1])

    def test_explicit_table_alias_and_offsets(self):
        self.assertEqual(fact(DIRECT, entry="p", outputMask=3)["dependencies"], [2, 1])
        for prefix, tail in (("-- 画板\n", ";"), ("SELECT 2; ", "; SELECT 1;"), ("", "")):
            self.assertEqual(fact(DIRECT, prefix=prefix, tail=tail, entry="p")["dependencies"], [2])
        self.assertEqual(fact(DIRECT.replace("p.y", "3"), entry="p")["dependencies"], [0])

    def test_renamed_prefix_preserves_remaining_slots(self):
        for sql in ("WITH src (x,y,z) AS (SELECT a,b,c FROM ink), "
                    "board(i) AS (SELECT z,y,x FROM src) SELECT i,y FROM board",
                    PREFIX+" SELECT a,c FROM src AS stage(b,c,a)",
                    PREFIX+" SELECT i,y FROM (SELECT z,y,x FROM src) AS stage(i)"):
            self.assertEqual(fact(sql, outputMask=3)["dependencies"], [4, 2])
        for suffix in (" AS s(y)", " AS s(i,j,k,l)", " AS s(i,i)"):
            self.assertEqual(fact(PREFIX+" SELECT i FROM src"+suffix)["comparison"], "unknown")

    def test_no_catalog_or_guessing(self):
        for rename in ("q.y", "p.*", "p.z", "mix(p.y)", '"y"', "p.y::text"):
            with self.subTest(rename=rename):
                self.assertEqual(fact(DIRECT.replace("p.y", rename), entry="p")["comparison"], "unknown")
        for suffix in ("(x,x)", "", "(x,y) WHERE x > 0", "(x,y) JOIN t ON p.x=t.z"):
            self.assertEqual(fact(DIRECT.replace("(x,y)", suffix), entry="p")["comparison"], "unknown")
        self.assertEqual(fact(COLUMNS, inputMask=8)["comparison"], "unknown")
        self.assertEqual(ask(COLUMNS, conditions="definitions")["reason"], "invalid_input")
        self.assertEqual(ask(COLUMNS, outputMask=0)["reason"], "invalid_input")

    def test_queue_needs_declared_column_evidence(self):
        source = (COLUMNS+";").encode()
        hit = dict(file=FILE, ruleId="columns", text=COLUMNS,
                   range=dict(byteOffset=dict(start=0, end=len(COLUMNS))))
        page = review(None, {FILE:source}, [hit], whole_match=True, facts=FACT, contract=OPTS)
        self.assertFalse(select(page, QUEUE)[0])
        for damage in (lambda f:f.pop("selection"), lambda f:f["nodes"][0]["edges"][0].pop("definition")):
            copy = deepcopy(page)
            damage(copy["items"][0]["after"]["facts"][FACT])
            self.assertTrue(select(copy, QUEUE)[0])
