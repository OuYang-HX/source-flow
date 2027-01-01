from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review_queue import select
from tests.test_argument_dependency import FACT, QUEUE, fact, review_page
from tests.test_argument_policy import report
from tests.test_observation_receiver import BODY


CONTROL = dict(conditions="observation", outputMask=1)
DRAW = """def sketch(x,y,z):
    if x > 0:
        if y > 0:
            draw(3, z)
"""


class ObservationConditions(TestCase):
    def test_distinguish_occurrence_and_assignment(self):
        plain = fact(DRAW, outputMask=1, conditions="definitions")
        self.assertEqual(plain["comparison"], "absent")
        f = fact(DRAW, **CONTROL)
        self.assertEqual(f["comparison"], "present", f)
        self.assertEqual((f["valueDependencies"], f["conditionDependencies"]), ([0], [3]))
        self.assertEqual(f["occurrenceDependencies"], 3)
        self.assertEqual([g["site"]["line"] for g in f["observationGuards"]], [2,3])
        both = fact(DRAW, outputMask=3, conditions="observation")
        self.assertEqual(both["dependencies"], [3,7])
        self.assertEqual(both["valueDependencies"], [0,4])
        self.assertEqual(both["conditionDependencies"], [3,3])

    def test_early_return_and_reconvergence(self):
        code = "def sketch(x,y):\n    if x: return\n    draw(y)\n"
        self.assertEqual(fact(code,**CONTROL)["occurrenceDependencies"],1)
        changed = code.replace("if x: return","if x: t=2")
        self.assertEqual(fact(changed,**CONTROL)["occurrenceDependencies"],0)
        src = "def sketch(x,y,z):\n    t=y\n    if x: t=1\n    if z: draw(t)\n"
        f = fact(src,**CONTROL)
        self.assertEqual(f["dependencies"],[7])
        self.assertEqual(f["occurrenceDependencies"],4)
        self.assertEqual(f["conditionDependencies"],[5])

    def test_access_through_array_and_direct_return(self):
        src = """class A {
            static int ink;
            static int sketch(int x) {
                int[] a = new int[2];
                a[1] = ink;
                if (a[1] > 0) { return 7; }
                return x;
            }
        }"""
        start = src.index("return")
        q = Request("A.java",start,src.index(";", start)+1,FACT,dict(CONTROL,entry="sketch", inputMask=2,
                    inputs="parameters-and-fields", selection="return",storage="indexed"))
        f = Inspector({q.file:src}).decide(q).answer["facts"][FACT]
        self.assertEqual(f["occurrenceDependencies"],2,f)
        self.assertEqual(f["valueDependencies"],[0])

    def test_queue_checks_all_guard_roots_and_combined_masks(self):
        p = review_page(DRAW,inputMask=4,**CONTROL)
        self.assertFalse(select(p,QUEUE)[0])
        for mutate in (lambda f:f.pop("observationGuards"), lambda f:f["observationGuards"].pop(),
                       lambda f:f.update(occurrenceDependencies=True),
                       lambda f:f["observationGuards"][0].update(root=0),
                       lambda f:f["observationGuards"].reverse(),
                       lambda f:f.update(conditions="definitions")):
            broken = deepcopy(p)
            mutate(broken["items"][0]["after"]["facts"][FACT])
            self.assertTrue(select(broken,QUEUE)[0])
        self.assertTrue(select(review_page(DRAW,**CONTROL),QUEUE)[0])
        self.assertTrue(select(report(DRAW, allow=[0,4],conditions="observation"),"argument-policy")[0])
        self.assertFalse(select(report(DRAW, allow=[3,7],conditions="observation"),"argument-policy")[0])

    def test_unmodelled_arrival_is_not_a_negative(self):
        for c in ("while x: draw(2)", "if x: return draw(3)", "x and draw(2)", "if unknown(x): draw(2)"):
            src = "def sketch(x,y):\n    "+c+"\n"
            self.assertEqual(fact(src, **CONTROL)["comparison"],"unknown",src)
        lines = ["def sketch(x,y):"] + ["    "*i+"if x:" for i in range(1,10)]+["    "*10+"draw(3)"]
        self.assertEqual(fact("\n".join(lines)+"\n",**CONTROL)["status"],"exhausted")

    def test_local_conditions_across_procedural_syntaxes(self):
        for ext, form in BODY.items():
            with self.subTest(language=ext):
                if ext=="py":
                    part = "if x > 0: draw(2)"
                elif ext in ("go","rs"):
                    part = "if x > 0 { draw(2); }"
                else:
                    part = "if (x > 0) { draw(2); }"
                src = form % part
                start = src.index("draw(")
                path = "Scene."+ext
                q = Request(path,start,start+len("draw(2)"),FACT,dict(CONTROL,entry="sketch",inputMask=1))
                f = Inspector({path:src}).decide(q).answer["facts"][FACT]
                self.assertEqual(f["comparison"], "present", f)
                self.assertEqual(f["occurrenceDependencies"], 1)
