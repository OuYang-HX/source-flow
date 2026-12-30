"""Classroom drawing examples are parsed as text only."""
from copy import copy
import unittest
from unittest.mock import patch

from jstring import Inspector, Request
from jstring import java_constant_hosts as hosts
from jstring.decision_errors import Exhausted
from jstring.guard_values import UnmodeledCondition
from jstring.java_projected_constants import verify


def drawing(count=2, value=3):
    ink = ("public final class Ink { public static final int WIDTH = " + str(value) + ";"
           + "".join(f"int shade{i}() {{ return {i} + 2; }}" for i in range(32)) + "}")
    board = "class Board {"
    options = dict(members="declared", loops="structured", integers="java32",
                   projection="constants", parents=[],
                   providers=[dict(file="Ink.java", start=ink.index("Ink"), end=ink.index("Ink")+3)])
    requests = []
    for i in range(count):
        board += f"void draw{i}() {{ "
        start = len(board)
        board += f"assert Ink.WIDTH == {3+i};"
        requests.append(Request("Board.java", start, len(board), "finite_assertions", options))
        board += "}"
    return {"Board.java": board + "}", "Ink.java": ink}, requests


def anchor(root):
    return root.named_children[-1].child_by_field_name("name")


class HostReuse(unittest.TestCase):
    def test_charges_binding_and_snapshot(self):
        files, _ = drawing()
        ev = Inspector(files).evaluator
        root, ink = ev.root_of("Board.java"), ev.root_of("Ink.java")
        charges = []

        def check(snapshot, name, spend=charges.append):
            verify(snapshot, root, [("Ink.java", name)], [], spend)

        with patch.object(hosts, "_header", wraps=hosts._header) as scan:
            check(ev, anchor(ink))
            check(ev, anchor(ink))
            self.assertEqual(scan.call_count, 2)
            self.assertEqual(charges, [root.descendant_count, ink.descendant_count] * 2)
            with self.assertRaises(Exhausted):
                check(ev, anchor(ink), unittest.mock.Mock(side_effect=[None, Exhausted("limit")]))
            other = Inspector(files).evaluator.root_of("Ink.java")
            with self.assertRaises(UnmodeledCondition):
                check(ev, anchor(other))
            with self.assertRaises(UnmodeledCondition):
                check(ev, anchor(root))
            self.assertEqual(scan.call_count, 2)
            for snapshot in (copy(ev), ev.updated(files)):
                check(snapshot, anchor(ink))
                self.assertIs(snapshot._java_constant_hosts[0](), snapshot)
            self.assertEqual(scan.call_count, 6)
            hosts.validate(root, [(ink, anchor(ink))], [], int)
            self.assertEqual(scan.call_count, 8)

    def test_same_spelling_and_foreign_tree(self):
        files, _ = drawing()
        files["Ink.java"] = "public class Ink { int Ink(){ return 2; } }"
        ev = Inspector(files).evaluator
        ink, board = ev.root_of("Ink.java"), ev.root_of("Board.java")
        method = anchor(ink).parent.child_by_field_name("body").named_children[0]
        wrong = [("Ink.java", method.child_by_field_name("name"))]
        right = [("Ink.java", anchor(ink))]
        with self.assertRaises(UnmodeledCondition):
            verify(ev, board, wrong, [], int)
        self.assertFalse(hasattr(ev, "_java_constant_hosts"))
        verify(ev, board, right, [], int)
        with self.assertRaises(UnmodeledCondition):
            verify(ev, board, wrong, [], int)
        other = Inspector(files).evaluator.root_of("Board.java")
        with patch.object(hosts, "_header", wraps=hosts._header) as scan:
            verify(ev, other, right, [], int)
            verify(ev, other, right, [], int)
            self.assertEqual(scan.call_count, 2)
        self.assertEqual(len(ev._java_constant_hosts[1]), 2)

    def test_role_and_limit(self):
        files, _ = drawing()
        files.update({f"C{i}.java": f"class C{i} {{}}" for i in range(12)})
        ev = Inspector(files).evaluator
        ink = ev.root_of("Ink.java")
        provider = [("Ink.java", anchor(ink))]
        for path in files:
            if path.startswith("C"):
                verify(ev, ev.root_of(path), provider, [], int)
        self.assertEqual(len(ev._java_constant_hosts[1]), 9)
        with self.assertRaisesRegex(UnmodeledCondition, "unsupported Java constant host"):
            verify(ev, ev.root_of("C0.java"), provider, provider, int)
        with self.assertRaises(UnmodeledCondition):
            verify(ev, ev.root_of("C0.java"), provider * 2, [], int)

    def test_sites_and_detachment(self):
        files, requests = drawing()
        view = Inspector(files)
        self.assertFalse(hasattr(view.evaluator, "_java_constant_hosts"))
        changed = drawing(value=4)[0]

        def failures(inspector, index):
            decision = inspector.decide(requests[index])
            self.assertEqual(decision.reason.value, "solved")
            return decision.answer["facts"]["finite_assertions"]["enabled"]["failureRows"]

        failures(view, 0).append(99)
        self.assertEqual(failures(view, 1), [0])
        for fresh in (Inspector(changed), view.updated(changed)):
            self.assertEqual(failures(fresh, 0), [0])
            self.assertEqual(failures(fresh, 1), [])
        self.assertEqual(failures(view, 0), [])
