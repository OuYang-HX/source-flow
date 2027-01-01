import unittest

from jstring.review import review
from tests.test_indexed_objects import FILE, IMPORTS, MARK, ask, sheet
from tests.test_object_paths import _relation
from tests.test_review_contract import record

OPTIONS = dict(scope="iteration")
IMPORT = IMPORTS + "import java.util.HashSet; import java.util.LinkedHashSet; "
FOREACH = " for(Ink item : tray) { x=item; }"
START = "HashSet<Ink> tray=new HashSet<>(); Ink x=b; "


def solve(body, imports=IMPORT):
    return ask(sheet(body,imports=imports),OPTIONS)


def snapshot(body):
    f = solve(body)["answer"]["facts"]["object_paths"]
    if not f["complete"]:
        raise AssertionError(f["reasons"])
    return f


class EncounterHeap(unittest.TestCase):
    def test_set_has_both_orders_and_same_reference_is_added_only_once(self):
        f = snapshot(START+"Ink alias=a; tray.add(a); tray.add(b); tray.add(alias);"+FOREACH)
        self.assertEqual(f["container"],"HashSet")
        self.assertEqual(_relation(f,"x","a"),"may")
        self.assertEqual(_relation(f,"x","b"),"may")
        self.assertEqual(_relation(f,"x","tray"),"distinct")
        self.assertEqual(len(f["paths"]),4)
        self.assertEqual(len({tuple(p["visited"]) for p in f["paths"]}),2)
        self.assertTrue(all(len(p["visited"])==2 for p in f["paths"]))
        self.assertIn("duplicate",[a["role"] for a in f["accesses"]])

    def test_order_flags_break_continue_and_empty(self):
        start = START.replace("HashSet","LinkedHashSet")
        empty = snapshot(start+FOREACH)
        self.assertEqual(_relation(empty,"x","b"),"must")
        self.assertTrue(all(p["visited"]==[] for p in empty["paths"]))
        src = start+"tray.add(a); tray.add(b); tray.add(a); "
        f = snapshot(src+"for(Ink item : tray) { if (flip && item == a) continue; x=item; break; }")
        self.assertEqual(_relation(f,"x","a"),"may")
        self.assertEqual([(p["mask"],len(p["visited"])) for p in f["paths"]],[(0,1),(1,2)])
        self.assertEqual(_relation(snapshot(src+FOREACH),"x","b"),"must")
        self.assertEqual(_relation(snapshot(src.replace("LinkedHashSet","ArrayList")+FOREACH),"x","a"),"must")

    def test_post_loop_heap_isolation_and_arrays(self):
        f = snapshot("Ink[] tray = new Ink[]{a,b,a}; Ink x=b;"+FOREACH)
        self.assertEqual(_relation(f,"x","a"),"must")
        src = START+"tray.add(a); tray.add(b); ArrayList<Ink> q=new ArrayList<>(); "
        after = "q.add(x); Ink y=q.get(0);"
        self.assertEqual(_relation(snapshot(src+FOREACH+after),"x","y"),"must")

    def test_mixed_sequences_keep_the_concrete_type_per_row(self):
        imports = IMPORT+"import java.util.List; "
        src = ("ArrayList<Ink> p=new ArrayList<>(); LinkedList<Ink> q=new LinkedList<>(); "
               "p.add(a); q.add(b); List<Ink> tray=flip?p:q; Ink x=b;"+FOREACH)
        f = solve(src,imports=imports)["answer"]["facts"]["object_paths"]
        self.assertTrue(f["complete"],f.get("reasons"))
        self.assertEqual(f["container"],"mixed")
        self.assertEqual([p["container"] for p in f["paths"]],["LinkedList","ArrayList"])
        self.assertEqual(_relation(f,"x","a"),"may")

    def test_reject_unproven_identity_mutation_or_overlap(self):
        for body in (START+FOREACH+FOREACH,
                     START+"tray.add(a);"+FOREACH.replace("x=item;", "tray.add(item);"),
                     START+"tray.add(a);"+FOREACH.replace("x=item;", "x=new Ink();"),
                     START+"tray.add(a);"+FOREACH.replace("x=item;", "x=item; done();"),
                     START+"tray.clear();"+FOREACH):
            self.assertEqual(solve(body)["reason"],"unsupported")
        self.assertEqual(solve(START+FOREACH,imports="import gallery.HashSet;")["reason"],"unsupported")
        files = sheet(START+FOREACH,imports=IMPORT)
        files["Ink.java"] = "class Ink {public int hashCode(){ return 0; }}"
        self.assertEqual(ask(files,OPTIONS)["reason"],"unsupported")

    def test_limit_is_before_orders_and_there_is_no_partial_fallback(self):
        init = START+"tray.add(a); tray.add(b);"
        src = init+"tray.add(new Ink());"*3+FOREACH
        got = solve(src)
        self.assertEqual(got["reason"],"exhausted")
        self.assertEqual(got["answer"]["facts"]["object_paths"]["paths"],[])
        f = snapshot(init+"tray.add(a);"*6+FOREACH)
        self.assertEqual(len(f["paths"]),4)

    def test_default_review_hides_encounter_order(self):
        src = sheet(START+"tray.add(a); tray.add(b);"+FOREACH,imports=IMPORT)
        for full in (False, True):
            report = review(None,{k:v.encode() for k,v in src.items()},[record(FILE,src[FILE],MARK)],
                            facts="object_paths",whole_match=True,contract=OPTIONS,include_values=full)
            f = report["items"][0]["after"]["facts"]["object_paths"]
            self.assertTrue(f["complete"])
            self.assertEqual("paths" in f,full)
