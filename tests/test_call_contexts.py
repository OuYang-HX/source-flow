"""A selected call is not interchangeable with other calls to the same declaration."""
import unittest
from unittest.mock import patch

from jstring import Inspector, Request
from jstring.callers import Callers
from jstring import named_callers
from jstring.review import review
from jstring.review_context import context_json
from tests.test_review_contract import record

HEAD = "def stamp(x): pass\ndef paper(x): stamp(x)\n"
PATH = "sheet.py"


def request(src, text="stamp(x)", **kwargs):
    pos = src.encode().index(text.encode(), src.encode().index(b"def paper"))
    options = dict({"model": "entry", "entry": "tick"}, **kwargs)
    return Request(PATH, pos, pos + len(text.encode()), "call_contexts", options)


def answer(src, text="stamp(x)", **kwargs):
    return Inspector({PATH: src}).decide(request(src, text, **kwargs)).to_dict()


def fact(reply):
    return reply["answer"]["facts"]["call_contexts"]


class CallContexts(unittest.TestCase):
    def test_witnesses_and_other_callers(self):
        src = HEAD + "def panel(b): paper(b)\ndef tick(u): panel(u)\ndef peer(y): stamp(y)\n"
        result = answer(src, model="shared-target", other="peer")
        self.assertEqual(result["reason"], "solved", result)
        row = fact(result)
        self.assertEqual(row["comparison"], "present")
        self.assertEqual([[src[s["byteOffset"]["start"]:s["byteOffset"]["end"]] for s in r["calls"]]
                          for r in row["evidence"]], [["panel(u)", "paper(b)", "stamp(x)"], ["stamp(y)"]])
        self.assertEqual(fact(answer(src, entry="peer"))["comparison"], "absent")
        self.assertEqual(fact(answer(src, model="reentry"))["comparison"], "absent")

    def test_cycle_requires_active_target_and_entry_route(self):
        src = ("def paper(n):\n    if n: zoom(n - 1)\n"
               "def zoom(i): paper(i)\ndef tick(x): zoom(x)\n")
        reply = answer(src, "zoom(n - 1)", model="reentry")
        self.assertEqual(reply["reason"], "solved", reply)
        self.assertEqual(fact(reply)["comparison"], "present")
        absent = answer(src.replace("tick(x): zoom(x)", "tick(x): pass"), "zoom(n - 1)", model="reentry")
        self.assertEqual(fact(absent)["comparison"], "absent")

    def test_cross_file_alias_and_incremental_snapshot(self):
        body = "from sheet import paper as canvas\ndef tick(a): canvas(a)\n"
        query = request(HEAD, entryFile="scene.py")
        first = Inspector({PATH: HEAD, "scene.py": body})
        with patch.object(named_callers, "_build", wraps=named_callers._build) as built:
            one = first.decide(query).to_dict()
            self.assertEqual(one["reason"], "solved", one)
            self.assertEqual(fact(one)["comparison"], "present")
            self.assertEqual(fact(one)["evidence"][0]["calls"][0]["file"], "scene.py")
            fact(one)["evidence"][0]["calls"].clear()
            self.assertEqual(len(fact(first.decide(query).to_dict())["evidence"][0]["calls"]), 2)
            self.assertEqual(built.call_count, 1)
            changed = first.updated({PATH: HEAD, "scene.py": "def tick(a): pass\n"})
            self.assertEqual(fact(changed.decide(query).to_dict())["comparison"], "absent")
            self.assertEqual(built.call_count, 2)

    def test_absence_requires_a_complete_search(self):
        src = HEAD + "def tick(a): paper(a)\n"
        for bad in (HEAD, src.replace("stamp(x): pass", "miss(x): pass"),
                    src + "def tick(x): pass\n", src.replace("paper(a)", "paper(a,a)")):
            result = answer(bad)
            self.assertEqual(result["reason"], "unsupported", result)
            self.assertEqual(fact(result)["evidence"], [])
            self.assertEqual(fact(result)["comparison"], "unknown")
        for limits in (dict(max_depth=1), dict(max_edges=0), dict(max_work=0), dict(max_calls=0)):
            view = Inspector({PATH: src})
            service = view._ensure_callers()
            view._callers = Callers(service.ev, service.resolver, service.unit_for, **limits)
            reply = view.decide(request(src)).to_dict()
            self.assertEqual(reply["reason"], "exhausted", reply)
            self.assertFalse(fact(reply)["evidence"])

    def test_bad_models_and_review(self):
        src = HEAD + "def tick(a): paper(a)\n"
        for kwargs in (dict(entry=""), dict(entry=7), dict(model="shared-target"),
                       dict(other="tick"), dict(model="guess"), dict(otherFile="peer.py")):
            self.assertEqual(answer(src, **kwargs)["reason"], "invalid_input")
        row = record(PATH, src, "stamp(x)", start=src.rindex("stamp(x)"))
        report = review(None, {PATH: src.encode()}, [row], facts="call_contexts", captures="X",
                        contract=dict(model="entry", entry="tick"))
        self.assertIn(b'"comparison":"present"', context_json(report))
