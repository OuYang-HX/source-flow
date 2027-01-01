from copy import deepcopy
from unittest import TestCase

from jstring.review_queue import select
from tests.test_handle_markers import analyze, fact, QUESTION
from tests.test_handle_views import BASE, DECLS
from tests.test_view_obligations import DECL, PRIOR

MARKS = dict(BASE, **PRIOR, check="prior-views", classify="markers")
TEXT = DECLS+DECL+"""def paint(t):
    x = issue(1)
    v = crop(x)
    mark(x)
    erase(v)
    color(x)
    retire(x)
"""
POINTS = ("issue(1)", "crop(x)", "mark(x)", "erase(v)", "color(x)", "retire(x)")


class ViewRoles(TestCase):
    def test_each_view_marker_is_scoped_to_its_question(self):
        report = analyze(TEXT, POINTS, options=MARKS)
        self.assertFalse(select(report,QUESTION)[0])
        self.assertEqual(select(report,QUESTION)[1]["supporting"],5)
        self.assertEqual(len(select(report,"handle-state")[0]),5)
        self.assertEqual([fact(row).get("marker",{}).get("role") for row in report["items"]],
                         ["acquire","derive","mark","withdraw",None,"release"])
        plain = TEXT.replace("    mark(x)\n    erase(v)\n","")
        proj = dict(BASE,check="release-view",classify="markers")
        check = analyze(plain, POINTS[-2:], options=proj)
        self.assertEqual([fact(row)["comparison"] for row in check["items"]],["support","absent"])
        self.assertEqual(fact(check["items"][0])["marker"]["role"],"use")

    def test_invalid_role_or_check_never_excludes_an_observation(self):
        report = analyze(TEXT, ["mark(x)"], options=MARKS)
        for alter in (lambda f: f.pop("check"), lambda f: f.update(check=[]),
                      lambda f: f.update(check="live-views"), lambda f: f.update(model="released-use"),
                      lambda f: f["marker"].update(role="use"), lambda f: f["marker"].pop("actual")):
            changed = deepcopy(report)
            alter(fact(changed["items"][0]))
            self.assertEqual(select(changed,QUESTION)[0],changed["items"])

    def test_only_a_resolved_placeholder_is_support(self):
        for code,point in ((TEXT.replace("crop(k): return k","crop(k): pass"),"crop(x)"),
                           (TEXT.replace("erase(k): pass","erase(k): color(k)"),"erase(v)"),
                           (TEXT.replace("erase(v)","v.erase(x)"),"v.erase(x)"),
                           (TEXT.replace("mark(x)","mark(x,x)"),"mark(x,x)")):
            r = analyze(code,[point],options=MARKS)
            self.assertEqual(select(r,QUESTION)[0],r["items"])
        r = analyze(TEXT.replace("    erase(v)\n",""),["mark(x)","color(x)"],options=MARKS)
        self.assertEqual([fact(x)["comparison"] for x in select(r,QUESTION)[0]],["present"])
        self.assertEqual(select(r,QUESTION)[1]["supporting"],1)
