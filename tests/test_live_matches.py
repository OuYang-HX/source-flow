"""Coverage for streaming matches, bounded snapshot caches and public field contracts."""
from copy import deepcopy
import io
import json
from pathlib import Path
import unittest

from jstring import Inspector
from jstring.inspection import _PackedRelations, STANDARD
from jstring.review_context import _fact_summary

ROOT = Path(__file__).resolve().parents[1]


class LiveMatches(unittest.TestCase):
    def setUp(self):
        self.folder = ROOT/"examples/dataflow"
        self.raw = (self.folder/"matches.ndjson").read_text(encoding="utf-8")
        self.rows = [json.loads(line) for line in self.raw.splitlines()]
        self.files = {"examples/dataflow/"+f:(self.folder/f).read_bytes() for f in ("Panel.java","Layout.java")}
        self.view = Inspector(self.files)

    def test_input_forms_and_detached_outputs(self):
        original = deepcopy(self.rows)
        results = list(self.view.annotate(self.rows,captures="WIDTH"))
        self.assertEqual(self.rows,original)
        for data,captures in ((io.StringIO(self.raw),"$WIDTH"),(io.StringIO(json.dumps(self.rows)),
                               {"ui-width":"WIDTH"}),(iter(self.rows),"WIDTH")):
            self.assertEqual(list(self.view.annotate(data,captures=captures)),results)
        numbers = [row["analysis"]["facts"]["state"].get("value") for row in results]
        self.assertEqual(numbers,[4,7,3,None])
        results[0]["analysis"]["facts"]["state"]["evidence"].clear()
        repeated = next(self.view.annotate(self.rows,captures="WIDTH"))
        self.assertTrue(repeated["analysis"]["facts"]["state"]["evidence"])
        together = list(self.view.annotate(self.rows,facts="state,constraints",captures="WIDTH"))
        self.assertEqual(together[-1]["analysis"]["facts"]["constraints"]["interval"],{"lower":3,"upper":10})
        self.assertEqual(self.rows,original)

    def test_windows_and_order(self):
        seen = []
        def inputs():
            for i in range(71):
                seen.append(i)
                row = self.rows[i%4]
                yield dict(row,rank=i,file=".\\"+row["file"].replace("/","\\"))
        it = self.view.annotate(inputs(),captures="WIDTH")
        self.assertFalse(seen)
        head = next(it)
        self.assertEqual(len(seen),32)
        answers = [head,*it]
        self.assertEqual([r["rank"] for r in answers],list(range(71)))
        self.assertTrue(all("facts" in r["analysis"] for r in answers))

    def test_malformed_stale_or_unavailable_records(self):
        match = self.rows[0]
        incorrect = deepcopy(match)
        incorrect["metaVariables"]["single"]["WIDTH"]["text"] = "wrong"
        wrong = [dict(match,file="../Panel.java"),dict(match,file=None),dict(match,language="Python"),
                 dict(match,text="wrong"),dict(match,metaVariables={}),incorrect]
        outputs = list(self.view.annotate([*wrong,match],captures="WIDTH"))
        self.assertTrue(all("error" in r["analysis"] for r in outputs[:-1]))
        self.assertEqual(outputs[-1]["analysis"]["facts"]["state"]["value"],4)
        for data in (self.raw,[None],[dict(match,analysis={})],io.StringIO('{"a":1,"a":2}')):
            with self.assertRaises(ValueError):
                list(self.view.annotate(data))
        for invalid in ("$",{"ui-width":42},False):
            with self.assertRaises(ValueError):
                list(self.view.annotate([],captures=invalid))
        self.assertIn("error",next(self.view.annotate([match],captures={}))["analysis"])

    def test_update_rechecks_companions_and_captures(self):
        other = self.view.updated({k:v.replace(b"row.width = width;",b"row.width = width + 2;")
                                   for k,v in self.files.items()})
        def value(view):
            return next(view.annotate(self.rows[1:2],captures="WIDTH"))["analysis"]["facts"]["state"]["value"]
        self.assertEqual((value(self.view),value(other),value(self.view)),(7,9,7))
        shifted = other.updated({k:b"\n"+v for k,v in self.files.items()})
        self.assertIn("error",next(shifted.annotate(self.rows,captures="WIDTH"))["analysis"])
        self.assertNotIn("error",next(self.view.annotate(self.rows))["analysis"])

    def test_exact_unicode_bytes_and_whole_match(self):
        source = "def width():\n    # 色\n    return 17"
        start = source.encode().index(b"17")
        row = {"text":"17","file":"x.py","range":{"byteOffset":{"start":start,"end":start+2}}}
        view = Inspector({"x.py":source})
        self.assertEqual(next(view.annotate([row]))["analysis"]["facts"]["state"]["value"],17)


class PackedRelations(unittest.TestCase):
    def test_both_limits_replacement_and_isolation(self):
        cache = _PackedRelations()
        for i in range(7):
            cache.put(i,{"groups":[i]})
        self.assertEqual(list(cache.items),[3,4,5,6])
        cache.get(3)["groups"].clear()
        cache.put(7,{"groups":[7]})
        self.assertIsNone(cache.get(4))
        self.assertEqual(cache.get(3),{"groups":[3]})
        cache.put(7,{"big":"x"*40000})
        cache.put(8,{"big":"x"*40000})
        self.assertEqual(list(cache.items),[8])
        cache.put(9,{"large":"x"*65536})
        self.assertIsNone(cache.get(9))
        self.assertLessEqual(cache.size,65536)
        self.assertEqual(cache.size,sum(map(len,cache.items.values())))

    def test_no_snapshot_crossing_or_mutable_payload(self):
        args = ", ".join("boolean b"+str(i) for i in range(5))
        statements = " ".join(f"Brush c{i} = a; if(b{i}) c{i}=z;" for i in range(5))
        code = ("class Brush {} class Page { static Brush line("+args+") { "
                "Brush a=new Brush(); Brush z=new Brush(); "+statements+" return c1; } }")
        file = "Page.java"
        start = code.index("return")
        view = Inspector({file:code})
        def read(v):
            return v.at(file,start,start+10,facts="object_relations")["facts"]["object_relations"]
        expected = read(view)
        self.assertTrue(expected["complete"],expected["reasons"])
        self.assertIsNotNone(view._packed_relations)
        read(view)["groups"][0]["objects"].clear()
        self.assertEqual(read(view),expected)
        fresh = view.updated({file:code})
        self.assertIsNone(fresh._packed_relations)
        self.assertEqual(read(fresh),expected)


class PublicFieldMapping(unittest.TestCase):
    def setUp(self):
        self.code = 'def swap(tile):\n    x = tile["wide"]\n    return [tile["high"], x]'
        self.view = Inspector({"art.py":self.code})
        self.roles = [{"source":s,"target":i,"range":[0,2]} for i,s in enumerate(("wide","high"))]

    def ask(self,fields):
        return self.view.assess("art.py",0,len(self.code),fact="field_mapping",contract={"fields":fields})

    def test_explicit_isolated_policy_and_compact_context(self):
        self.assertNotIn("field_mapping",STANDARD)
        wrong = self.ask(self.roles)
        result = wrong["facts"]["field_mapping"]
        self.assertTrue(result["complete"],result["reasons"])
        self.assertEqual(result["comparison"],"different")
        self.assertEqual(result["witness"]["inputs"],[0,1])
        revised = [dict(r,target=1-r["target"]) for r in self.roles]
        self.assertEqual(self.ask(revised)["facts"]["field_mapping"]["comparison"],"equivalent")
        self.assertEqual(self.ask(self.roles),wrong)
        reduced = _fact_summary(wrong)["facts"]["field_mapping"]
        self.assertEqual((reduced["fields"],reduced["missing"]),(2,0))
        self.assertNotIn("witness",reduced)
        self.assertNotIn("wide",json.dumps(reduced))
        bare = self.view.at("art.py",0,len(self.code),facts="field_mapping")["facts"]["field_mapping"]
        self.assertFalse(bare["complete"])
        self.assertEqual(bare["comparison"],"unknown")

    def test_reject_ambiguous_contract(self):
        for fields in ([],[self.roles[0]]*2,[dict(self.roles[0],target=False)],
                       [dict(self.roles[0],range=[0])],[dict(self.roles[0],range=[1,0])],
                       [dict(self.roles[0],range=[0,2**53])],[dict(self.roles[0],extra=True)]):
            with self.assertRaises(ValueError):
                self.ask(fields)
