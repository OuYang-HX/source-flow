"""Independent choices for declared Java constants and post-tested loops."""
import unittest
from unittest.mock import patch

from jstring import Inspector, Request
from jstring.finite_assertions import _plan

OPTIONS = {"members": "declared", "loops": "structured"}
BASIC = {"members": "private", "loops": "basic"}


def sample(body, fields="", signature="void paint(boolean flag)"):
    data = f"class Page {{ {fields} {signature} {{ {body} }} }}".encode()
    start = data.rindex(b"assert ")
    key = ("Page.java", start, data.index(b";", start) + 1, "finite_assertions")
    return Inspector({"Page.java": data}), key


def fact(view, key, options=OPTIONS):
    answer = view.decide(Request(*key, options)).to_dict()
    if not answer["answer"]:
        raise AssertionError(answer)
    return answer["answer"]["facts"]["finite_assertions"]


class AssertionOptionsTests(unittest.TestCase):
    def test_loop_and_member_choices_are_separate(self):
        loops = "int n = 0; do { n++; } while(n < 2);"
        for prefix in ("", loops):
            for fields in ("", "static final int width = 7;"):
                body = prefix + ("assert width == 7;" if fields else "assert flag;")
                view, key = sample(body, fields)
                for policy in (OPTIONS, BASIC, dict(OPTIONS, loops="basic"),
                               dict(BASIC, loops="structured"), None):
                    with self.subTest(prefix=prefix, fields=fields, policy=policy):
                        p = policy or BASIC
                        good = (not fields or p["members"] == "declared") and (
                            not prefix or p["loops"] == "structured")
                        self.assertEqual(fact(view, key, policy)["complete"], good)
                self.assertEqual(fact(view, key, BASIC), fact(view, key, None))

    def test_initialization_choice_and_order_are_snapshot_local(self):
        view, key = sample("assert this.count == 5;", "final int count = 5;")
        contract = OPTIONS.copy()
        ask = Request(*key, contract)
        with patch("jstring.finite_assertions._plan", wraps=_plan) as plan:
            first = view.decide(ask)
            more = view.decide_many([ask, Request(*key), ask])
            self.assertEqual(plan.call_count, 2)
            self.assertEqual([i.reason.value for i in more], ["solved", "unsupported", "solved"])
            nested = first.answer["facts"][key[-1]]
            nested["enabled"]["witnesses"][0]["path"][0]["byteOffset"]["end"] = -5
            nested["assumptions"].clear()
            self.assertEqual(view.decide(ask).to_dict(), more[0].to_dict())
            self.assertNotEqual(first.to_dict(), more[2].to_dict())
            contract.update(members="private")
            self.assertEqual(view.decide(ask).reason.value, "unsupported")
            contract.update(members="declared")
            edited = view.updated({"Page.java": view.evaluator._data[key[0]].replace(b"= 5;", b"= 6;", 1)})
            self.assertEqual(fact(edited, key)["enabled"]["failureRows"], [0, 1])
            self.assertEqual(fact(view, key)["enabled"]["failureRows"], [])

    def test_do_visits_and_later_failure(self):
        view, key = sample("""
            int n = 0;
            do {
                n++;
                if (n == 2) continue;
                assert flag || n == 1;
            } while(n < 4);
        """)
        answer = fact(view, key)
        on, off = answer["enabled"], answer["disabled"]
        self.assertEqual(on["verdict"], "always-pass", answer)
        self.assertEqual(on["visitCounts"], [2, 3])
        self.assertEqual(on["failureRows"], [0])
        self.assertEqual(off["visitCounts"], [3, 3])
        self.assertEqual(off["failureRows"], [])
        self.assertTrue(on["mayRepeat"] and off["mayRepeat"])
        path = on["laterFailureWitness"]["path"]
        self.assertEqual([s["kind"] for s in path].count("continue"), 1)
        self.assertEqual([s["value"] for s in path if s["kind"] == "assert"], [True, False])

    def test_nearest_loop_and_for_update(self):
        view, key = sample("""
            int n = 0;
            for (int i = 0; i < 4; i++) {
                switch (i) { case 1: continue; case 2: break; default: n++; }
                int j = 0;
                do { j++; if (j == 1) continue; n++; } while(j < 2);
            }
            assert n == 5;
        """)
        answer = fact(view, key)
        self.assertEqual(answer["enabled"]["verdict"], "always-pass", answer)
        self.assertFalse(answer["enabled"]["mayRepeat"])
        path = answer["enabled"]["witnesses"][0]["path"]
        self.assertEqual(sum(s["kind"] == "continue" for s in path), 4)

    def test_eight_iterations_and_abstention_do_not_leak_partial_rows(self):
        for bound, reason in ((8, "solved"), (9, "exhausted")):
            view, key = sample("int n = 0; do { n++; assert n != 3 || flag; } while(n < %d);" % bound)
            answer = fact(view, key)
            self.assertEqual(answer["status"], reason)
            if bound == 8:
                self.assertEqual(answer["enabled"]["visitCounts"], [3, 8])
            else:
                self.assertFalse(answer["complete"])
                for mode in ("enabled", "disabled"):
                    self.assertEqual(answer[mode]["rows"], {})
                    self.assertEqual(answer[mode]["witnesses"], [])
                    self.assertNotIn("failureRows", answer[mode])

    def test_contract_shape_and_errors_survive_batching(self):
        view, key = sample("assert flag;")
        invalid = ({}, {"members": "declared"}, dict(OPTIONS, loops=True),
                   dict(OPTIONS, members=1), dict(OPTIONS, members=[]), dict(OPTIONS, option=0))
        replies = view.decide_many([Request(*key, c) for c in (*invalid, OPTIONS)])
        self.assertEqual([r.reason.value for r in replies], ["invalid_input"] * len(invalid) + ["solved"])
        fresh, key = sample("assert flag;")
        with patch("jstring.finite_assertions._plan", side_effect=ValueError("unplanned failure")):
            with self.assertRaisesRegex(ValueError, "unplanned failure"):
                fresh.decide(Request(*key, OPTIONS))
