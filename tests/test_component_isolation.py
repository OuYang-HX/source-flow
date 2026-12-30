"""The reusable fact is about the scope, never the answer at a read."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Reason, local_components
from evaluation.quality.binding_cost import _containers
from tests.test_local_components import locate, rows
from tests.test_text_choices import AXES, case


class ComponentIsolation(TestCase):
    def test_walk_once_rebind_reads(self):
        src = 'function page(tag){let x="ice";let a=x; x=tag; let b=x;return b;}'
        file, last = locate(src, "js", word="x")
        pos = src.index("a=x") + 2
        first = replace(last, start=pos, end=pos+1)
        view = Inspector({file: src})
        with patch.object(local_components, "_walk", wraps=local_components._walk) as walk:
            with patch("jstring.input_transfer._walk", side_effect=AssertionError("redundant walk")):
                found = view.decide_many([first, last, first])
                self.assertEqual([rows(d)["comparison"] for d in found],
                                 ["literal-only", "parameter-component", "literal-only"])
                self.assertEqual(view.decide(last), found[1])
                self.assertEqual(walk.call_count, 1)
                self.assertEqual(Inspector({file: src}).decide(first), found[0])
                self.assertEqual(walk.call_count, 2)

    def test_interleaved_public_nodes_are_owned_once(self):
        src = 'def double(x): return x+x\ndef label(p):\n    hue=p+3\n    tone=double(hue)+hue\n    return tone\n'
        file, arg = locate(src)
        opts = dict(arg.contract, returns="expressions")
        query = replace(arg, contract=opts)
        local = replace(arg, start=src.rindex("hue"), end=src.rindex("hue")+3)
        view = Inspector({file: src})
        answers = view.decide_many([query, local, arg, local, query, arg])
        self.assertEqual([d.reason for d in answers], [Reason.SOLVED, Reason.SOLVED, Reason.UNSUPPORTED]*2)
        ids = [v for decision in answers for v in _containers(decision.answer)]
        self.assertEqual(len(ids), len(set(ids)))
        baseline = answers[-2]
        for node in rows(answers[0])["nodes"]:
            node.clear()
        for key in ("assumptions", "reasons"):
            rows(answers[0])[key].append("unrelated")
        self.assertEqual(view.decide(query), baseline)
        legacy = view.assess(file, arg.start, arg.end, fact=arg.fact, contract=opts)
        self.assertEqual(legacy, baseline.answer)
        legacy["facts"][arg.fact]["nodes"].clear()
        self.assertEqual(view.decide(query), baseline)

    def test_caller_budget_and_faults_still_apply_after_a_hit(self):
        src = 'def label(tag):\n    tone=tag+"7"\n    return tone\n'
        file, req = locate(src)
        view = Inspector({file: src})
        self.assertEqual(view.decide(req).reason, Reason.SOLVED)
        callers = view._ensure_callers()
        before = callers.max_work
        callers.max_work = 0
        self.assertEqual(view.decide(req).reason, Reason.EXHAUSTED)
        callers.max_work = before
        with patch.object(local_components._Local, "writes", side_effect=ValueError("unplanned")):
            with self.assertRaisesRegex(ValueError, "unplanned"):
                view.decide(req)

    def test_scope_rejection_and_alias_priority(self):
        for body, message in (("let t=arguments;", "possible aliased parameter access"),
                              ("let t={arguments};", "possible aliased parameter access"),
                              ("let t=arguments;eval(t);", "expected an isolated local scope")):
            src = "function f(p){" + body + "let tone=p;return tone;}"
            file, req = locate(src, "js")
            view = Inspector({file:src})
            for _ in range(2):
                answer = view.decide(req)
                self.assertEqual(answer.reason, Reason.UNSUPPORTED)
                self.assertEqual(answer.diagnostics, (message,))

    def test_no_shared_row_ids_or_evidence(self):
        view, req = case(AXES)
        first, second = view.decide_many([req, req])
        all_ids = list(_containers(first.answer)) + list(_containers(second.answer))
        self.assertEqual(len(all_ids), len(set(all_ids)))
        rows(first)["evidence"][0].clear()
        self.assertEqual(second, view.decide(req))
