from unittest import TestCase

from jstring import Inspector,Request
from jstring.review import review
from jstring.review_context import context_json
from tests.test_review_contract import record


FILE = "Mural.java"
POINT = "int picked = 3;"
FACT = "object_paths"
SCOPE = dict(scope="completion")


def stage(body,extra="",*,tile="Tile next;"):
    return ("class Tile { " + tile + " } class Mural { " + extra
            + " static void trace(boolean repeat) { Tile x = new Tile(); Tile y = new Tile(); "
            + body + " } }")


def query(source, point=POINT):
    raw = source.encode()
    start = raw.index(point.encode())
    return Inspector({FILE:raw}).decide(Request(FILE,start,start+len(point.encode()),FACT,SCOPE))


def solve(body,extra="",**options):
    result = query(stage(body+" "+POINT,extra,**options))
    return result.reason.value, result.answer["facts"][FACT]


def relation(fact):
    ids = {row["id"] for row in fact["variables"] if row["name"] in ("x","y")}
    return next(p["relation"] for p in fact["pairs"] if {p["left"],p["right"]}==ids)


class StructuredObjectPaths(TestCase):
    def test_allocation_occurrences_and_independent_inputs(self):
        state,f = solve("for (int i=0; i<3; ++i) { y=x; x=new Tile(); } if (repeat) { x=y; }")
        self.assertEqual(state,"solved")
        self.assertEqual(relation(f),"may")
        self.assertEqual([r["visit"] for r in f["allocations"]], [1,1,1,2,3])
        self.assertEqual([e["detail"] for e in f["transfers"] if e["kind"]=="iteration"], [1,2,3]*2)

    def test_direct_helper_preserves_pending_throw_and_prior_writes(self):
        state,f = solve("try { coat(x,y); } catch (RuntimeException issue) { x=x.next; }",
                        "static void coat(Tile a, Tile b){ a.next=b; throw new ArithmeticException(); }")
        self.assertEqual(state,"solved")
        self.assertEqual(relation(f),"must")
        self.assertTrue(all(e["detail"]=="ArithmeticException" for e in f["transfers"]))

    def test_early_completion_and_no_normal_row(self):
        state,f=solve("if (repeat) { return; } y=x;")
        self.assertEqual(state,"solved")
        self.assertEqual([row["outcome"] for row in f["outcomes"]],["reached","bypassed"])
        state,f=solve("Tile spare=x.next; y=spare.next;")
        self.assertEqual(state,"unsupported")
        self.assertTrue(f["controlComplete"])
        self.assertEqual(f["pairs"],[])
        self.assertEqual([row["exception"] for row in f["outcomes"]],["NullPointerException"]*2)

    def test_division_and_builtin_parser(self):
        state,f=solve('try { int i = Integer.parseInt("ff",16); int d=i-255; int q=1/d; }'
                      'catch (NumberFormatException bad) { y=new Tile(); } catch (ArithmeticException z) { y=x; }')
        self.assertEqual(state,"solved")
        self.assertEqual(relation(f),"must")
        state,f=solve('try { Integer.parseInt("2",2); } catch (NumberFormatException err) { y=x; }')
        self.assertEqual(state,"solved")
        self.assertEqual(relation(f),"must")

    def test_rhs_throws_before_null_store(self):
        state,f=solve("Tile empty=null; try { empty.next = blow(); }"
                      "catch (IllegalStateException ex) { y=x; } catch (NullPointerException ex) {}",
                      "static Tile blow(){ throw new IllegalStateException(); }")
        self.assertEqual(state,"solved")
        self.assertEqual(relation(f),"must")

    def test_recursive_returns_and_cleanup_override(self):
        state,f = solve("x=pick(x,y,4);",
            "static Tile pick(Tile a,Tile b,int n){ if(n>0){return pick(b,a,n-1);}"
            "try {return a;} finally {return b;} }")
        self.assertEqual(state,"solved")
        self.assertEqual(relation(f),"must")

    def test_do_not_infer_instance_failure_for_static_or_unknown_members(self):
        state,f=solve("Tile empty=null; try { y=empty.next; } catch(NullPointerException e) { y=x; }",
                      tile="static Tile next;")
        self.assertEqual(state,"unsupported")
        self.assertFalse(f["controlComplete"])
        state,f=solve("try { other(); } finally { return; }")
        self.assertEqual(state,"unsupported")
        self.assertFalse(f["controlComplete"])

    def test_signed_int_reachability_and_short_circuit(self):
        # A syntactic branch can be present yet infeasible for every input.
        for initializer, expected in (("7", "distinct"), ("-7", "must"), ("0x7fffffff + 1", "must")):
            state,f = solve(f"int depth={initializer}; if (depth<=-2) {{ x=y; }}")
            self.assertEqual((state,relation(f)),("solved",expected))
        state,f = solve("if (repeat && false) { x=y; }")
        self.assertEqual((state,relation(f)),("solved","distinct"))

    def test_bounded_calls_loops_and_unsafe_selection(self):
        for body in ("int n=0; while(n<33){n++;}", "for(;;) { }"):
            state,f = solve(body)
            self.assertEqual(state,"exhausted")
            self.assertFalse(f["controlComplete"])
            self.assertFalse(f["paths"])
        state,f=solve("loop();","static void loop(){ loop(); }")
        self.assertEqual(state,"exhausted")
        decision=query(stage("while(repeat){"+POINT+" break; }"))
        self.assertEqual(decision.reason.value,"unsupported")

    def test_no_projection_artifacts_escape_review(self):
        source=stage("if(repeat){y=x;} "+POINT)
        report=review(None,{FILE:source.encode()},[record(FILE,source,POINT)],
                      captures="X",facts=FACT,contract=SCOPE)
        answer=report["items"][0]["after"]["facts"][FACT]
        self.assertTrue(answer["complete"])
        self.assertFalse({"outcomes","paths","transfers"} & answer.keys())
        page=context_json(report)
        self.assertIn(b'"controlComplete":true',page)
        self.assertNotIn(b"repeat",page)
