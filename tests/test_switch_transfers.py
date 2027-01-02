"""Carry integer states through branches, helper returns, loops and paired callers."""
from copy import deepcopy
from unittest import TestCase

from jstring.review_queue import select
from jstring.shape_schema import digest
from jstring.switch_program import partition
from tests import test_condition_state as condition
from tests import test_integer_contract as joint
from tests import test_range_java_links as links
from tests import test_range_reverse_java as incoming
from tests.test_guarded_range import ARG, FACT, ask, draw


def result(body,options=ARG):
    return ask(draw(body+" emit(tone);"),"emit(tone)",options).answer["facts"][FACT]


class SwitchTransfers(TestCase):
    def test_affine_preimages_match_direct_enumeration(self):
        keys = {4:0,-2:1,11:2,0:3,-10:4}
        for a in range(-5,6):
            for b in range(-7,8):
                for default in (None,5):
                    parts = list(partition((a,b),-27,19,keys,default))
                    self.assertEqual([(x,i) for lo,hi,i in parts for x in range(lo,hi+1)],
                                     [(x,keys.get(a*x+b,default)) for x in range(-27,20)])
                    self.assertTrue(all(lo<=hi for lo,hi,_ in parts))

    def test_signed_full_domain_with_early_return_and_default(self):
        f = result("switch(tone){case 0: return; case -1: tone=9; break; default: tone=1;}",
                   dict(ARG,minParameter=-(1<<31),maxParameter=(1<<31)-1))
        self.assertEqual((f["reached"],f["below"],f["above"],f["maximum"]),((1<<32)-1,0,1,9))

    def test_no_match_preserves_state_and_case_writes_do_not_redispatch(self):
        f = result("switch(2-tone*2){case 0: tone=2; case 1: tone+=6; break; case 2: return;}",
                   dict(ARG,minParameter=0,maxParameter=5))
        self.assertEqual((f["reached"],f["above"],f["minimum"],f["maximum"]),(5,1,2,8))

    def test_nearest_break_and_bounded_loop(self):
        f = result("int k=0; while(k<2){ switch(tone){case 0: tone=2; break; "
                   "case 2: switch(k){case 0: tone=4; break; default: tone=6;} break; "
                   "default: tone+=1; } k++; }",dict(ARG,arithmetic="finite",minParameter=0,maxParameter=2))
        self.assertEqual(f["comparison"],"absent",f.get("reasons"))
        self.assertEqual((f["reached"],f["minimum"],f["maximum"]),(3,5,6))

    def test_snapshot_helper_has_early_value_returns(self):
        source = links.HELPER.replace("return x+1;",
            "switch(x){case 0: return 5; case 4: return 8;} return x;")
        files = {**links.FILES,"tones/Hue.java":source}
        f = links.ask(files).answer["facts"][FACT]
        self.assertEqual(f["comparison"],"present",f.get("reasons"))
        self.assertEqual((f["reached"],f["above"],f["minimum"],f["maximum"]),(5,1,1,8))
        self.assertTrue(select(links.compare(links.FILES,files),"range-change")[0])

    def test_caller_and_helper_switches_in_different_files(self):
        files = dict(incoming.FILES)
        files[incoming.BOARD] = files[incoming.BOARD].replace("if(x<0) return;",
            "switch(x){case -2: return; case -1: x=1; break; default: if(x<0) return;}")
        files[incoming.SCALE] = files[incoming.SCALE].replace("return x*2;",
            "switch(x){case 5: return 9;} return x*2;")
        f = incoming.ask(files).answer["facts"][FACT]
        self.assertEqual(f["comparison"],"absent",f.get("reasons"))
        self.assertEqual((f["reached"],f["minimum"],f["maximum"]),(7,0,4))
        r = incoming.page(incoming.FILES,files)
        self.assertFalse(select(r,"guarded-range")[0])
        self.assertTrue(select(r,"range-change")[0])
        for defect in ("value","label","transfer","offset"):
            edited = deepcopy(r)
            proof = edited["items"][0]["after"]["facts"][FACT]
            step = proof["routes"][0][0]["program"][0]
            arm = step["arms"][0]
            if defect=="value":
                step["value"] = ["int",5]
            elif defect=="label":
                arm["labels"] = [-1]
            elif defect=="transfer":
                arm["transfer"] = "explicit"
            else:
                arm["site"] = step["selector"]
            proof.pop("evidenceTag")
            proof["evidenceTag"] = digest(proof)
            self.assertTrue(select(edited,"guarded-range")[0],defect)

    def test_joint_and_condition_models_share_the_state(self):
        body = "int a=x; int b=y; switch(y-x){case 3: a=y; break; case 4: return;}"
        f = joint.ask(body).answer["facts"][joint.FACT]
        self.assertEqual((f["reached"],f["violations"]),(12,3))
        test = "if(x<0){emit(x);}"
        src = condition.paint("switch(x){case 0: x=-2; break; default: x=1;}",test)
        f = condition.ask(src,test).answer["facts"][condition.FACT]
        self.assertEqual((f["trueCount"],f["falseCount"]),(1,20))

    def test_nonlocal_transfers_and_unsupported_labels_stay_unknown(self):
        for body in ("switch(tone){case 1: int local=4; tone=local;}",
                     "switch(tone){case key: tone=1;}", "switch(tone){case 1: continue;}",
                     "switch(tone){case 2: tone=next(tone);}", "switch(tone){case 2: case 2: break;}"):
            self.assertEqual(result(body)["comparison"],"unknown",body)

    def test_rewriting_a_helper_as_an_equivalent_switch_preserves_the_queue(self):
        src = links.HELPER.replace("return x+1;",
            "switch(x){case 0: return 1; default: return x+1;}")
        r = links.compare(links.FILES,{**links.FILES,"tones/Hue.java":src})
        item = r["items"][0]
        left,right = [item[key]["facts"][FACT] for key in ("before","after")]
        self.assertNotEqual(left["assumptions"],right["assumptions"])
        self.assertFalse(select(r,"range-change")[0])
        self.assertFalse(select(r,"guarded-range")[0])
        right["assumptions"] = left["assumptions"]
        right.pop("evidenceTag")
        right["evidenceTag"] = digest(right)
        self.assertTrue(select(r,"range-change")[0])
