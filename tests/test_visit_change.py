"""Compare repeated observations without flattening their order."""
from copy import deepcopy
from unittest import TestCase

from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_guarded_range import FACT, ask, draw
from tests.test_integer_change import paired
from tests.test_integer_context import change
from tests.test_range_visits import VISITS


def loop(body, n="3"):
    return draw("for (int i = 0; i < "+n+"; i++) { "+body+" emit(y); }")


def page(old,new):
    return paired(old,new,"emit(y)",FACT,VISITS)


class VisitChanges(TestCase):
    def test_equal_counts_and_extrema_different_order(self):
        prefix = "int y = 0; for (int i = 0; i < 3; i++) { "
        old = draw(prefix+"y=i; emit(y); }")
        new = draw(prefix+"y=2-i; emit(y); }")
        report = page(old,new)
        self.assertFalse(select(report,"guarded-range")[0])
        diff = change(report)
        self.assertEqual(diff["observation"],"visits")
        self.assertEqual(diff["different"],7)
        self.assertEqual(diff["first"],dict(input=-2,visit=1,change="value",before=0,after=2))
        self.assertFalse(select(page(old,old.replace("y=i","y=0+i")),"range-change")[0])

    def test_shorter_sequence_and_no_visits_for_one_input(self):
        old = loop("y = 1;").replace("for (","int y=0; for (")
        report = page(old,old.replace("i < 3","i < 2"))
        self.assertEqual(change(report)["first"],dict(input=-2,visit=3,change="value",before=1,after=None))
        diff = change(page(old,old.replace("i < 3","i < tone+2")))
        self.assertEqual(diff["removed"],1)
        self.assertEqual(diff["first"],dict(input=-2,visit=1,change="removed",before=1,after=None))

    def test_replay_tracks_the_marker_and_its_ordered_values(self):
        src = draw("int y=0; for(int i=0;i<3;i++){emit(y); y+=1;}")
        report = page(src,src)
        self.assertFalse(select(report,"guarded-range")[0])
        for key in ("marker","sequence","count","opcode"):
            copy = deepcopy(report)
            f = copy["items"][0]["after"]["facts"][FACT]
            visit = f["program"][-1]["body"][0]
            if key=="marker":
                visit["observer"] = "shade"
            if key=="sequence":
                f["pieces"][0][2].reverse()
            if key=="count":
                f["observations"] += 1
            if key=="opcode":
                visit["op"] = "observe"
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(copy,"guarded-range")[0],key)

    def test_both_arms_and_the_suffix_contribute_to_subsequent_visits(self):
        src = draw("""int y=0;
            for(int i=0;i<4;i++) {
                if (i%2==1) { emit(y); } else { y+=1; }
                y+=1;
            }
            unrelated();
        """)
        f = ask(src,"emit(y)",VISITS).answer["facts"][FACT]
        self.assertEqual(f["pieces"],[[-2,4,[2,5]]])
        self.assertEqual(f["firstViolation"],dict(input=-2,visit=2,value=5))

    def test_nested_loops_helpers_and_sibling_evaluation(self):
        src = """class Paint {
            static int gain(int x) { return x * 2; }
            static void draw(int x) {
                for(int i=0; i<2; i++) {
                    for(int j=0; j<2; j++) { emit(gain(i)+j, x); }
                }
            }
        }"""
        opts = dict(VISITS,helpers="locals")
        f = ask(src,"emit(gain(i)+j, x)",opts).answer["facts"][FACT]
        self.assertEqual(f["pieces"],[[-2,4,[0,1,2,3]]])
        src = src.replace(", x)",", 1/x)")
        self.assertEqual(ask(src,"emit(gain(i)+j, 1/x)",opts).reason.value,"unsupported")

    def test_contract_requires_a_direct_named_effect_free_marker(self):
        src = draw("while(tone>0){emit(tone); tone--;}")
        for change in (dict(observer="x.y"),dict(observer=2),dict(callers="locals"),dict(arithmetic="float")):
            self.assertEqual(ask(src,"emit(tone)",dict(VISITS,**change)).reason.value,"invalid_input")
        self.assertEqual(ask(draw("emit(tone);"),"emit(tone)",VISITS).reason.value,"unsupported")
