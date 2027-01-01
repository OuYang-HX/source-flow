from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select
from tests.test_review_contract import record

FILE, FACT = "gallery.py", "handle_state"
DECLS = """def issue(k): return k
def loan(k): return k
def crop(k): return k
def refresh(k): pass
def color(k): pass
def wipe(k): pass
def retire(k): pass
"""
BASE = dict(model="views", acquire="issue", derive="crop", release="retire", use="color")


def question(steps, check="owner-ended", helpers="", **opts):
    text = DECLS+helpers+"def paint(turn):\n    "+steps.replace("; ","\n    ")+"\n"
    call = "retire(x)" if check.startswith("release-") else "color(x)"
    pos = len(text.encode()) + 4
    text += "    "+call+"\n"
    return text, Request(FILE, pos, pos+len(call), FACT, dict(BASE,check=check,**opts))


def result(*args, **kwargs):
    code, req = question(*args, **kwargs)
    d = Inspector({FILE:code}).decide(req)
    return d.reason.value, d.answer["facts"][FACT]


class Views(TestCase):
    def test_ending_a_root_and_overwriting_a_root_alias_are_different(self):
        head = "r = issue(5); p = crop(r); x = crop(p); y = r; r = issue(5)"
        for key, expected in (("r","absent"), ("y","present")):
            state, f = result(head+"; releaseCopy("+key+")",
                              helpers="def releaseCopy(a): retire(a)\n")
            self.assertEqual((state,f["comparison"]),("solved",expected))
            self.assertEqual((f["selectedOwner"],f["viewPath"]),(0,[0,1,2]))
            self.assertEqual(f["ownerEnded"],key=="y")
            if key=="y":
                self.assertEqual(len(f["events"][f["witnessEvent"]]["sites"]),2)
        self.assertEqual(result("r = issue(1); x = crop(r); r = issue(1)")[1]["comparison"],"absent")

    def test_old_and_new_versions_do_not_mix_and_root_remains_valid(self):
        head = "r = issue(2); old = crop(r); refresh(r); refresh(r); x = "
        for expr, valid, version in (("old",False,0),("r",True,2),("crop(r)",True,2)):
            _, f = result(head+expr, "expired-view", refresh="refresh")
            self.assertEqual((f["viewVersion"],f["ownerVersion"],f["expired"]), (version,2,not valid))
        state, f = result(head+"crop(old)", "expired-view", refresh="refresh")
        self.assertEqual((state, f["complete"]),("unsupported",False))

    def test_clear_is_shared_but_uses_the_bound_root(self):
        s = "x = issue(5); y = issue(5); z = crop(x); color(z); wipe("
        for expr, expected in (("x","absent"),("y","present"),("z","unknown")):
            _, f = result(s+expr+")","release-marked",clear="wipe")
            self.assertEqual(f["comparison"],expected)

    def test_release_rights_and_attempted_releases(self):
        for step in ("x = loan(1)", "a = issue(2); x = crop(a)", "x = issue(3); retire(x)"):
            _, f = result(step, "release-invalid", otherAcquire="loan")
            self.assertEqual(f["comparison"],"present")
            self.assertIn("witnessEvent",f)
        for step in ("x = loan(1); retire(x)", "x = issue(1); retire(x); color(x)",
                     "a = issue(1); x = crop(a); retire(x)"):
            self.assertEqual(result(step,"release-invalid",otherAcquire="loan")[0],"unsupported")

    def test_evidence_must_keep_the_dependency_and_version(self):
        code,q = question("r = issue(4); refresh(r); x = crop(r)", "expired-view",
                          refresh="refresh",branches="zero-tests")
        saved = review(None, {FILE:code.encode()}, [record(FILE,code,"color(x)")],
                       whole_match=True, facts=FACT, contract=q.contract)
        self.assertFalse(select(saved,"handle-state")[0])
        for mutate in (lambda p: p.update(viewVersion=0), lambda p: p.update(ownerVersion=True),
                       lambda p: p.update(viewPath=[False,1]), lambda p: p.update(check="owner-ended"),
                       lambda p: p.update(selectedOwner=1), lambda p: p.update(expired=True),
                       lambda p: p["events"][3].update(parent=True),
                       lambda p: p["events"][3].update(parent=1)):
            report = deepcopy(saved)
            mutate(report["items"][0]["after"]["facts"][FACT]["paths"][0])
            self.assertTrue(select(report,"handle-state")[0])

    def test_closed_options_limit_and_unresolved_calls(self):
        code,q = question("x = issue(1)")
        for extra in (dict(check="wrong"),dict(check=[]),dict(derive="issue"),
                      dict(refresh="refresh"),dict(check="release-invalid"),dict(branches=True)):
            bad = Request(FILE,q.start,q.end,FACT,dict(q.contract,**extra))
            self.assertEqual(Inspector({FILE:code}).decide(bad).reason.value,"invalid_input")
        self.assertEqual(result("x = issue(1); "+"; ".join(f"y{i} = crop(x)" for i in range(32)))[0],
                         "exhausted")
        self.assertEqual(result("r = issue(2); x = crop(r+1)")[0],"unsupported")
        self.assertEqual(result("r = issue(2); x = crop(r); retire(r); x = crop(x)")[0],"unsupported")

    def test_batch_isolation_and_same_roles_different_question(self):
        code,q = question("r = issue(1); x = crop(r)")
        at = code.encode().index(b"color(x)")
        code += "    retire(x)\n"
        end = code.encode().rindex(b"retire(x)")
        close = Request(FILE,end,end+9,FACT,dict(BASE,check="release-view"))
        self.assertEqual(q.start,at)
        instance = Inspector({FILE:code})
        group = [q,close,q,close]
        batch = instance.decide_many(group)
        self.assertEqual([d.to_dict() for d in batch],[instance.decide(r).to_dict() for r in group])
        self.assertEqual([d.answer["facts"][FACT]["comparison"] for d in batch],
                         ["absent","present","absent","present"])
