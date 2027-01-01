from dataclasses import replace
from unittest import TestCase

from jstring import Inspector, Request
from jstring.direct_calls import Unresolved


TOP = "static void shade(int p, int q){}"
INIT = "int slots[2]={x,y};"
CALL = "shade(slots[1],slots[0])"


def sample(top=TOP, init=INIT, earlier="", target=CALL):
    prefix = top + "void sketch(int x,int y){" + init + earlier
    path = "tiles.cpp"
    view = Inspector({path: prefix + target + ";}"})
    return view, Request(path, len(prefix), len(prefix)+len(target), "argument_dependency",
                         dict(entry="sketch", storage="indexed", inputMask=1, outputMask=3))


class ArrayScope(TestCase):
    def test_by_value_keeps_each_argument_and_does_not_leak_to_default_lookup(self):
        view, q = sample()
        node = view.evaluator.exact_node(q.file, q.start, q.end)
        for _ in range(2):
            with self.assertRaises(Unresolved):
                view._ensure_callers().resolver.resolve(q.file, node)
            f = view.decide(q).answer["facts"][q.fact]
            self.assertEqual(f["dependencies"], [2, 1], f)
        policy = replace(q, fact="argument_policy", contract=dict(entry="sketch", storage="indexed", allow=[2, 1]))
        self.assertEqual(view.decide(policy).answer["facts"][policy.fact]["comparison"], "absent")
        finite = replace(q, fact="input_influence", contract=dict(model="arguments", mask=1,
                                                                 storage="indexed", outputMask=3))
        self.assertEqual(view.decide(finite).answer["facts"][finite.fact]["comparison"], "changes")

    def test_references_shadowing_ambiguity_and_indirect_calls_stay_open(self):
        for options in (dict(top=TOP.replace("int p", "int &p")), dict(top=""),
                        dict(top=TOP + "static void shade(long x,long y){}"),
                        dict(top="void sketch(int,int);"+TOP),
                        dict(init=INIT+"int shade[2]={y,x};"),
                        dict(init=INIT+"int &ref=slots[0];"), dict(earlier="change(slots);"),
                        dict(init="int slots[x]={x,y};"), dict(init="int *slots[2]={&x,&y};")):
            with self.subTest(options=options):
                v, q = sample(**options)
                self.assertEqual(v.decide(q).to_dict()["reason"], "unsupported")
