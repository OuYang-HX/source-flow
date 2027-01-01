"""Scope admission, proof identity, charged work and lifetime of cached names."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Reason, Request
from jstring import argument_returns, native_origins
from jstring.decision_errors import Exhausted
from tests.test_native_origins import ARG, C, FACT, OPTS


class OriginScopes(TestCase):
    def test_admit_repeated_late_module_and_ignore_scans(self):
        source = 'def cap(s): return s\n' + ''.join(
            f'def print{i}(): show(cap("shade{i}"))\n' for i in range(5))
        files = {f"s{i}.py":source for i in range(7)}
        view = Inspector(files)
        opts = dict(boundary="function", returns="text", selection="argument")
        shared = view._ensure_callers()

        def ask(index, which=0):
            expr = f'cap("shade{which}")'
            start = source.index(expr)
            r = view.decide(Request(f"s{index}.py",start,start+len(expr),FACT,opts))
            self.assertEqual(r.reason,Reason.SOLVED,r.diagnostics)

        for i in range(4):
            ask(i)
        for i in range(4,7):
            ask(i)
        self.assertEqual([k[0] for k in shared._projected_scopes], list(files)[:4])
        ask(0,1)
        with patch.object(argument_returns,"_walk", wraps=argument_returns._walk) as walk:
            for j in range(1,5):
                ask(6,j)
            self.assertEqual(walk.call_count, 2)
        self.assertEqual([k[0] for k in shared._projected_scopes], ["s2.py","s3.py","s0.py","s6.py"])
        self.assertIsNone(view.updated({"s6.py":source+"\n"})._ensure_callers()._projected_scopes)

    def test_native_check_is_shared_but_charged(self):
        files = {"Board.c":C}
        view = Inspector(files)
        root = view.evaluator.root_of("Board.c")
        seen = []
        q = SimpleNamespace(file="Board.c", callers=view._ensure_callers(), spend=seen.append)
        with patch.object(native_origins,"_check_file",wraps=native_origins._check_file) as call:
            first = native_origins._file_names(q,root,False)
            self.assertEqual(first, native_origins._file_names(q,root,False))
            self.assertEqual(call.call_count, 1)
        self.assertIsInstance(first, frozenset)
        self.assertEqual(seen, [1+root.descendant_count]*2)
        def reject(cost):
            self.assertEqual(cost, 1+root.descendant_count)
            raise Exhausted("budget")

        q.spend = reject
        with self.assertRaises(Exhausted):
            native_origins._file_names(q,root,False)

    def test_new_file_and_failed_plan_do_not_reuse_names(self):
        view = Inspector({"Sheet.cpp":C})
        start = C.index(ARG)
        req = Request("Sheet.cpp",start,start+len(ARG),FACT,OPTS)
        with patch.object(native_origins,"_check_file",wraps=native_origins._check_file) as check:
            self.assertEqual(view.decide(req).reason,Reason.SOLVED)
            self.assertEqual(view.decide(req).reason,Reason.SOLVED)
            self.assertEqual(check.call_count,1)
            changed = view.updated({"Sheet.cpp":C+"\n#define ART 1\n"})
            self.assertEqual(changed.decide(req).reason,Reason.UNSUPPORTED)
            self.assertIsNone(changed._ensure_callers()._projected_scopes)
            self.assertEqual(view.decide(req).reason,Reason.SOLVED)
