"""Strict event decisions must preserve typed limits and surface solver faults."""
import unittest
from unittest.mock import patch

from jstring import Inspector, Reason, Request
from jstring.decision_errors import Exhausted, InvalidInput, Unsupported, is_strict

SOURCE = """def draw(a:bool):
    if a: prime()
    line()

def roll():
    hue=41
    mark(hue)
"""
FILE = "paint.py"


def loc(text):
    index = SOURCE.index(text)
    return dict(start=index, end=index+len(text))


def req(fact):
    args = dict(initial=0, phase="before", allowed=[1],
                events=[dict(loc("prime()"), next=[1, 1])])
    at = loc("line()")
    if fact == "event_order":
        args = dict(predecessor=loc("prime()"))
    if fact == "alias_events":
        at = loc("mark(hue)")
        args = dict(initial=0, phase="after", allowed=[1], tickets=[loc("41")],
                    events=[dict(at, next=[1, 1])])
    if fact == "event_balance":
        args = dict(initial=0, phase="before", lower=0, upper=1,
                    events=[dict(loc("prime()"), delta=1)])
    if fact == "condition":
        fact = "guarded_events"
        at = loc("if a: prime()")
        args["comparison"] = "condition"
    return Request(FILE, at["start"], at["end"], fact, args)


ROUTES = {"event_protocol": "event_protocol._routes", "guarded_events": "guarded_events._routes",
          "event_balance": "event_protocol._routes", "alias_events": "alias_events._routes",
          "condition": "event_condition._routes", "event_order": "event_order._routes"}


def fresh():
    return Inspector({FILE: SOURCE})


class EventDecisionErrors(unittest.TestCase):
    def test_bounded_examples(self):
        for name in ROUTES:
            with self.subTest(fact=name):
                decision = fresh().decide(req(name))
                self.assertEqual(decision.reason, Reason.SOLVED, decision.to_dict())

    def test_unexpected_failure_preserves_its_identity(self):
        for fact, target in list(ROUTES.items()) + [("event_order", "event_order.enclosing"),
                                                    ("guarded_events", "guarded_events._compile"),
                                                    ("alias_events", "alias_events._compile")]:
            for error in (ValueError("internal error"), OverflowError("internal overflow")):
                with self.subTest(target=target, fact=fact, kind=type(error).__name__):
                    with patch("jstring." + target, side_effect=error):
                        with self.assertRaises(type(error)) as context:
                            fresh().decide(req(fact))
                        self.assertIs(context.exception, error)
                    self.assertFalse(is_strict())

    def test_typed_limits_and_siblings(self):
        for fact, target in ROUTES.items():
            other = "event_order" if fact != "event_order" else "event_protocol"
            for fault, reason in ((Exhausted("small"), Reason.EXHAUSTED),
                                  (InvalidInput("invalid parameter"), Reason.INVALID_INPUT),
                                  (Unsupported("unavailable"), Reason.UNSUPPORTED),
                                  (RecursionError(), Reason.EXHAUSTED)):
                with self.subTest(fact=fact, kind=type(fault).__name__):
                    with patch("jstring." + target, side_effect=fault):
                        left, center, right = fresh().decide_many([req(other), req(fact), req(other)])
                    self.assertEqual([left.reason, center.reason, right.reason],
                                     [Reason.SOLVED, reason, Reason.SOLVED])
                    self.assertIsNone(center.answer)
                    self.assertTrue(center.diagnostics)
                    self.assertEqual(left, right)
                    self.assertFalse(is_strict())

    def test_legacy_refusals_still_have_empty_witnesses(self):
        for name in ("event_protocol", "guarded_events", "alias_events", "event_balance", "event_order"):
            with self.subTest(fact=name):
                item = req(name)
                where = "event_order.enclosing" if name == "event_order" else ROUTES[name]
                with patch("jstring." + where, side_effect=ValueError("legacy")):
                    response = fresh().assess(FILE, item.start, item.end, fact=name, contract=item.contract)
                part = response["facts"][name]
                self.assertIs(part["complete"], False)
                self.assertEqual(part["status"], "unknown")
                self.assertEqual(part["witnesses"], [])
