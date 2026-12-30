"""Cache invariants for complete positional returns in an immutable view."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from jstring import Inspector, Request
from jstring.argument_returns import describe
from jstring.argument_sources import _Query
from jstring.structure import enclosing
from tests.test_argument_returns import FACT, OPTION, PY, inspect, token


class ProjectedReports(unittest.TestCase):
    def test_only_complete_and_separate_from_default(self):
        bad = PY.replace("return y", "return y+1")
        view = Inspector({"a.py": bad})
        self.assertFalse(inspect(bad, view=view)["complete"])
        self.assertIsNone(view._ensure_callers()._projected_reports)
        for policy in (False, True):
            view = Inspector({"a.py": PY}, literal_endpoints=policy)
            item = inspect(view=view)
            expected = deepcopy(item)
            self.assertIsNone(view._argument_sources)
            item["paths"][0]["steps"].clear()
            with patch.object(_Query, "run", side_effect=AssertionError("recomputed complete report")):
                self.assertEqual(inspect(view=view), expected)
            start = PY.rindex("dot")
            a, b = view.decide_many([Request("a.py", start, start+3, FACT, opt) for opt in (None, OPTION)])
            self.assertEqual(a.answer["facts"][FACT]["paths"][0]["terminal"]["kind"], "opaque-call")
            self.assertEqual(b.answer["facts"][FACT], expected)
            self.assertIsNot(a.answer["facts"][FACT], b.answer["facts"][FACT])

    def test_snapshot_does_not_reuse_changed_helper(self):
        view = Inspector({"a.py": PY})
        original = inspect(view=view)
        other = PY.replace("return y", "return x")
        new = view.updated({"a.py": other})
        self.assertIsNone(new._ensure_callers()._projected_reports)
        actual = inspect(other, view=new)
        site = actual["paths"][0]["terminal"]["site"]
        self.assertEqual(token(other, site), "2")
        self.assertEqual(inspect(view=view), original)
        self.assertNotEqual(actual, original)

    def test_detached_direct_access_and_strict_revalidation(self):
        view = Inspector({"a.py": PY})
        reference = inspect(view=view)
        pos = PY.rindex("dot")
        node = view.evaluator.exact_node("a.py", pos, pos+3)
        unit = view._unit(enclosing(node), "python")
        item = describe(view._ensure_callers(), "a.py", node, unit)
        item["paths"].clear()
        self.assertEqual(inspect(view=view), reference)
        with patch("jstring.argument_returns._selection", return_value=0):
            changed = inspect(view=view)
            self.assertNotEqual(changed, reference)
        self.assertEqual(inspect(view=view), reference)
        reports = view._ensure_callers()._projected_reports
        self.assertEqual(reports.weight, sum(x[2] for x in reports.entries.values()))

    def test_limits_and_eviction(self):
        for count in (1, 5):
            source = "def pick(a,b): return b\n"
            indices = []
            for key in range(23):
                source += f"def f{key}():\n    k0={key}\n"
                for i in range(count):
                    source += f"    k{i+1}=pick(0,k{i})\n"
                source += f"    return k{count}\n"
                indices.append(source.rindex("k"))
            view = Inspector({"a.py": source})

            def lookup(i):
                return view.assess("a.py", i, i+2, fact=FACT, contract=OPTION)["facts"][FACT]

            expected = [lookup(pos) for pos in indices]
            self.assertTrue(all(r["complete"] for r in expected))
            reports = view._ensure_callers()._projected_reports
            self.assertLessEqual(len(reports.entries), 16)
            self.assertLessEqual(reports.weight, 512)
            self.assertEqual(reports.weight, sum(v[2] for v in reports.entries.values()))
            for pos, original in reversed(list(zip(indices, expected))):
                self.assertEqual(lookup(pos), original)

    def test_budget_limited_does_not_enter_cache(self):
        source = "def pick(x): return x\ndef draw():\n    k0=1\n" + "".join(
            f"    k{i}=pick(k{i-1})\n" for i in range(1, 8)) + "    dot=k7\n    return dot\n"
        view = Inspector({"a.py": source})
        for _ in range(2):
            self.assertTrue(inspect(source, view=view)["truncated"])
            self.assertIsNone(view._ensure_callers()._projected_reports)

    def test_namespace_cache_does_not_discount_work(self):
        from jstring.argument_sources import ArgumentSources
        view = Inspector({"a.py": PY})
        pos = PY.rindex("dot")
        node = view.evaluator.exact_node("a.py", pos, pos+3)
        callers = view._ensure_callers()
        unit = view._unit(enclosing(node), "python")

        def compute():
            query = _Query(ArgumentSources(callers), returns=True)
            answer = query.run("a.py", node, unit)
            return answer, query.work

        first = compute()
        self.assertTrue(first[0]["complete"])
        self.assertEqual(len(callers._projected_scopes), 1)
        with patch("jstring.argument_returns._walk", side_effect=AssertionError("rebuilt scope")):
            self.assertEqual(compute(), first)
        other = view.updated({"a.py": PY})
        self.assertIsNone(other._ensure_callers()._projected_scopes)

    def test_scope_counts_and_invalid_bindings(self):
        files = {f"p{i}.py": PY for i in range(6)}
        view = Inspector(files)
        for name in files:
            self.assertTrue(inspect(file=name, view=view)["complete"])
        self.assertEqual(len(view._ensure_callers()._projected_scopes), 4)
        many = PY + "".join(f"def f{i}(): return 8\n" for i in range(129))
        large = Inspector({"a.py": many})
        self.assertTrue(inspect(many, view=large)["complete"])
        self.assertIsNone(large._ensure_callers()._projected_scopes)
        unsupported = PY + "def side():\n    global pick\n    pick = draw\n"
        changed = Inspector({"a.py": unsupported})
        self.assertFalse(inspect(unsupported, view=changed)["complete"])
        self.assertIsNone(changed._ensure_callers()._projected_scopes)
