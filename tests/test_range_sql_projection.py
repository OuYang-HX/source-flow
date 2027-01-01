"""Evaluate a single integer projection only on keys admitted by WHERE."""
from copy import deepcopy
from unittest import TestCase

from jstring.review import review
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_guarded_range import FACT, ask
from tests.test_integer_context import change
from tests.test_review_contract import record


DIV = dict(selection="divisor",column="x",minParameter=-5,maxParameter=5)
VALUE = dict(DIV,selection="value",minAllowed=0,maxAllowed=6)
PATH = "Swatch.sql"


def project(term,guard="",policy=DIV):
    sql = "SELECT "+term+" FROM inks AS i "+guard
    return ask(sql,term,policy,PATH).answer["facts"][FACT]


def paired(term,left,right):
    base = "SELECT "+term+" FROM inks WHERE "
    before,after = base+left,base+right
    return review({PATH:before.encode()},{PATH:after.encode()},[record(PATH,after,term)],
                  before_records=[record(PATH,before,term)],whole_match=True,facts=FACT,contract=DIV)


class IntegerProjection(TestCase):
    def test_negative_and_positive_denominators_can_exclude_zero(self):
        f = project("18 / (i.x + 1)","WHERE i.x <> -1")
        self.assertEqual(f["comparison"],"absent",f.get("reasons"))
        self.assertEqual((f["reached"],f["minimum"],f["maximum"],f["zero"]),(10,-4,6,0))
        g = project("18 % (x + 1)")
        self.assertEqual((g["comparison"],g["firstZero"]),("present",dict(input=-1)))

    def test_sql_null_and_formula(self):
        f = project("x*2","WHERE x IN (-4,2,3,NULL)",VALUE)
        self.assertEqual(f["comparison"],"present",f.get("reasons"))
        self.assertEqual((f["reached"],f["below"],f["above"]),(3,1,0))
        self.assertTrue(f["filter"]["unknownRanges"])
        spec = dict(DIV,selection="formula",scale=2,offset=1)
        g = project("x + x + 1","WHERE x >= 1",spec)
        self.assertEqual((g["reached"],g["mismatches"]),(5,0))

    def test_filter_before_finite_expression_and_overflow(self):
        opt = dict(VALUE,arithmetic="finite")
        self.assertEqual(project("8 / x","WHERE x <> 0",opt)["reached"],10)
        self.assertEqual(project("8 / x","",opt)["comparison"],"unknown")
        self.assertEqual(project("2147483647+x","WHERE x < 1",VALUE)["reached"],6)
        self.assertEqual(project("2147483647+x","WHERE x > 0",VALUE)["comparison"],"unknown")

    def test_no_vacuous_success_or_partial_query(self):
        for term,guard in (("12 / x","WHERE x < -5"), ("12 / x","WHERE x NOT IN (1,NULL)"),
                           ("12 / x","WHERE y > 0"),("12 / other.x",""),("12 / shift(x)",""),
                           ("12 / x", "JOIN canvas ON i.x = canvas.x"),("12 / x","WHERE x > 1 LIMIT 1")):
            with self.subTest(term=term,guard=guard):
                self.assertEqual(project(term,guard)["comparison"],"unknown")
        sql = "SELECT 12 / x, 7 FROM inks WHERE x > 1"
        self.assertEqual(ask(sql,"12 / x",DIV,PATH).reason.value,"unsupported")

    def test_same_line_rejects_ambiguous_positions_and_changed_relations(self):
        t = "12 / x"
        b = "SELECT 12 / x FROM inks WHERE x > 0"
        for table,count in (("inks",2),("artwork",1)):
            a = "SELECT 12 / x FROM "+table+" WHERE x >= 1"
            p = review({PATH:b.encode()},{PATH:a.encode()},[record(PATH,a,t) for _ in range(count)],
                       before_records=[record(PATH,b,t)],whole_match=True,facts=FACT,contract=DIV)
            self.assertTrue(all(i["status"]=="unpaired" for i in p["items"]))

    def test_filter_change_and_projection_replay(self):
        page = paired("12 / x","x > 0","x >= 0")
        self.assertEqual(change(page)["first"],dict(input=0,change="added",before=None,after=0))
        self.assertTrue(select(page,"guarded-range")[0])
        same = paired("12 / x","x > 0","x >= 1")
        self.assertFalse(select(same,"guarded-range")[0])
        self.assertFalse(select(same,"range-change")[0])
        for key in ("ranges","site","ref","operator"):
            bad = deepcopy(same)
            f = bad["items"][0]["after"]["facts"][FACT]
            if key=="ranges":
                f["filter"]["ranges"][0][0] = 0
            elif key=="site":
                f.pop("whereSite")
            elif key=="ref":
                f["filter"]["references"] = f["references"]
            else:
                f["operatorSite"]["byteOffset"]["end"] += 2
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(bad,"guarded-range")[0],key)
