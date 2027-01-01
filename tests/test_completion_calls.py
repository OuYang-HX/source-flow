"""Completion under exact receiver calls, without a compiler or a JVM."""
from unittest import TestCase

from evaluation.quality import completion_heap_study as study
from tests.test_completion_heap import FACT, POINT, query, relation, solve


class CompletionCalls(TestCase):
    def test_same_public_alias_matrix_with_more_control_evidence(self):
        folder = study.HERE / "results" / "completion_calls"
        current = study.observations(folder)
        old = study.observations()
        self.assertEqual(current["matrices"],old["matrices"])
        self.assertEqual(current["lessons"],old["lessons"])
        count = current["public"]
        self.assertEqual((count["unreached"],count["exhausted"],count["unknown"]),(6,2,12))
        # Check per-pair identities as well as the aggregate tables.
        def answers(root):
            packet = study.branch_probe.load(root/"replies.json.gz",study.read(root/"checks.json")["raw"])
            return {key:study.prior._fact(item) for key,item in packet["public"].items()}
        baseline, now = answers(study.ROOT), answers(folder)
        self.assertEqual(now.keys(),baseline.keys())
        for k, old_fact in baseline.items():
            for key in ("pairs","paths","variables"):
                self.assertEqual(now[k][key],old_fact[key])
            if old_fact.get("controlComplete"):
                self.assertEqual(now[k].get("outcomes"),old_fact.get("outcomes"))

    def test_receiver_is_the_current_allocation_across_recursive_calls(self):
        tile = ("Tile next; Tile pick(Tile a, int n){"
                "if(n==0){ return next; } next=a; return pick(a,n-1); }")
        state,f = solve("y=y.pick(x,3);",tile=tile)
        self.assertEqual((state,relation(f)),("solved","must"))
        self.assertTrue(f["controlComplete"])

    def test_inner_recursive_method_with_branch_dependent_return(self):
        extra = ("static class Brush { Tile tint(Tile first, Tile second, int n){"
                 "if(n==0){return first;} return tint(second,first,n-1); } }")
        state,f = solve("Brush b=new Brush(); y=b.tint(x,y,repeat?2:3);",extra)
        self.assertEqual((state,relation(f)),("solved","may"))

    def test_no_normal_return_yields_control_evidence_only(self):
        tile = ("Tile next; Tile walk(Tile p, int n){if(n==0){return p;}"
                "return walk(p.next,n-1);}")
        state,f = solve("x=x.walk(y,2);",tile=tile)
        self.assertEqual(state,"unsupported")
        self.assertTrue(f["controlComplete"])
        self.assertEqual([p.get("exception") for p in f["outcomes"]],["NullPointerException"]*2)
        self.assertEqual((f["pairs"],f["paths"]),([],[]))

    def test_exception_from_an_argument_precedes_recursive_entry(self):
        tile = ("Tile next; Tile take(int n){if(n>0){return take(1/(n-1));} return this;}")
        state,f = solve("try{y=y.take(1);}catch(ArithmeticException bad){y=x;}",tile=tile)
        self.assertEqual((state,relation(f)),("solved","must"))

    def test_recursive_receiver_and_constructor_stop_at_budget(self):
        for body,extra,tile in [
            ("x=x.spin();","","Tile spin(){return spin();}"),
            ("Brush b=new Brush();",
             "static void note(int i){} static class Brush {Brush next;"
             " Brush(){Mural.note(1); next=new Brush();}}",""),
        ]:
            state,f = solve(body,extra,tile=tile)
            self.assertEqual((state,f["controlComplete"],f["paths"]),("exhausted",False,[]))

    def test_unmaterialized_enclosure_can_be_forwarded_but_never_read(self):
        prefix = ("class Mural { Mural owner; class Color {} class Brush { Color c; "
                  "Brush(){ c=new Color(); ")
        suffix = ("} } void paint(){ Brush x=new Brush(); Brush y=x; "+POINT+" } }")
        f = query(prefix+suffix).answer["facts"][FACT]
        self.assertEqual(relation(f),"must")
        self.assertEqual([r["outer"] for r in f["enclosures"]],[None,None])
        f = query(prefix+"Mural other=Mural.this; "+suffix).answer["facts"][FACT]
        self.assertFalse(f["controlComplete"])
        endless = ("class Mural { class Brush {Brush more; Brush(){ more=new Brush(); }} "
                   "void paint(){Brush x=new Brush(); "+POINT+"}}")
        f = query(endless).answer["facts"][FACT]
        self.assertEqual((f["status"],f["controlComplete"]),("exhausted",False))

    def test_qualified_static_call_from_nested_owner_preserves_effects(self):
        extra = ("private static void coat(Tile a, Tile b){a.next=b;}"
                 "static class Brush {Brush(Tile a,Tile b){Mural.coat(a,b);}}")
        state,f = solve("Brush b=new Brush(x,y); x=x.next;",extra)
        self.assertEqual((state,relation(f)),("solved","must"))

    def test_shadow_or_ambiguous_dispatch_stays_unknown(self):
        for extra in [
            ("static void coat(Tile a){} static class Brush {Tile Mural; "
             "void apply(Tile a){Mural.coat(a);} }"),
            ("static void coat(Tile a){} static void coat(int n){} "
             "static class Brush {void apply(Tile a){Mural.coat(a);}}"),
            ("static class Brush {void apply(Tile a){tick(a);} "
             "void tick(Tile a){} void tick(int n){}}"),
        ]:
            state,f = solve("Brush b=new Brush(); b.apply(x);",extra,
                            tile="Tile next; void coat(Tile a){ a.next=this; }")
            self.assertEqual((state,f["controlComplete"]),("unsupported",False))
        src = ("class Tile {} class Mural { Tile pick(Tile a){return a;} "
               "void paint(){ Tile x=new Tile(); Tile y=pick(x); "+POINT+" }}")
        f = query(src).answer["facts"][FACT]
        self.assertFalse(f["complete"])
