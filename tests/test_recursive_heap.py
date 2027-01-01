"""Object identity across active recursive call states, including normal and abrupt exits."""
from unittest import TestCase

from evaluation.quality import recursive_heap_study as study
from tests.test_completion_heap import FILE,POINT,FACT,Inspector,Request,stage,relation


def solve(body,extra="",**options):
    code = stage(body+" "+POINT,extra,**options)
    start = code.index(POINT)
    request = Request(FILE,start,start+len(POINT),FACT,dict(scope="cycles"))
    return Inspector({FILE:code}).decide(request).answer["facts"][FACT]


class RecursiveHeap(TestCase):
    def test_shared_structure_is_not_two_equal_copies(self):
        f = solve("paint(x,y); paint(y,x);",
                  "static void paint(Tile a, Tile b){ if (a!=b) {paint(b,b);} }")
        self.assertTrue(f["controlComplete"])
        self.assertEqual(f["cycles"],[])
        self.assertEqual(relation(f),"distinct")

    def test_circular_heap_and_swapped_arguments(self):
        f = solve("x.next=y; y.next=x; x.blue=true; paint(x,y);",
                  "static void paint(Tile a, Tile b){ paint(b,a); }",
                  tile="boolean blue; Tile next;")
        self.assertFalse(f["complete"])
        self.assertTrue(f["controlComplete"])
        self.assertEqual(f["pairs"],[])
        for record in f["cycles"]:
            self.assertEqual((len(record["frames"]),record["reachableObjects"]),(3,2))

    def test_a_finishing_static_write_prevents_recurrence(self):
        f = solve("flag = false; paint(x);",
                  "static boolean flag; static void paint(Tile a){ if (!flag){flag=true; paint(a);} }")
        self.assertTrue(f["complete"])
        self.assertEqual(f["cycles"],[])

    def test_unobserved_slot_and_opaque_read(self):
        for read in ("", "String shade = tone;"):
            f = solve("x.repeat();",tile='String tone="ink"; void repeat(){'+read+' repeat();}')
            self.assertEqual(f["controlComplete"],not read)
            self.assertFalse(f["complete"])
            if read:
                self.assertNotIn("cycles",f)
            else:
                self.assertEqual([c["reachableObjects"] for c in f["cycles"]],[1,1])

    def test_cycle_is_not_an_exception_or_a_return(self):
        f = solve("if(repeat){loop();} y=x;",
                  "static void loop(){try{loop();}finally{return;}}")
        self.assertEqual([row["outcome"] for row in f["outcomes"]],["reached","cycle"])
        self.assertEqual([row["mask"] for row in f["paths"]],[0])
        self.assertEqual(relation(f),"must")
        self.assertEqual([r["mask"] for r in f["cycles"]],[1])

    def test_ordinary_and_public_studies(self):
        obs = study.observations()
        for result in obs["lessons"].values():
            self.assertEqual(dict(result),dict(exact=8,protected=2))
        self.assertEqual(dict(obs["public"]),dict(pairs=74,controlOnly=8,raised=6,cycles=2))
        self.assertEqual(dict(obs["frozen"]),{"alias/alias":24,"distinct/distinct":39,
                         "distinct/unknown":8,"alias/unknown":2,"distinct/alias":1})
