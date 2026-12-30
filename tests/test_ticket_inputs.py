"""Unannotated parameters opt into a finite domain per request only."""
import unittest

from jstring import Inspector
from jstring.review_context import _fact_summary


class ExplicitTicketInputs(unittest.TestCase):
    def test_alias_requires_a_separate_boolean_contract(self):
        text = ("function line(dark) { const a=17; const b=35; let c=a; "
                "start(c); if (dark) {c=b;} finish(c); }")
        file = "brush.js"
        def at(s):
            i = text.index(s)
            return dict(start=i,end=i+len(s))
        contract = dict(tickets=[at("17"),at("35")],phase="exit",allowed=[0],initial=0,
                        events=[dict(at("start(c)"),next=[1,2,2]),dict(at("finish(c)"),next=[2,0,2])])
        view = Inspector({file:text})
        def read(**fields):
            return view.assess(file,0,len(text),fact="alias_events",contract=dict(contract,**fields))
        old = read()
        self.assertFalse(old["facts"]["alias_events"]["complete"])
        item = read(booleanInputs=True)
        fact = item["facts"]["alias_events"]
        self.assertTrue(fact["complete"],fact["reasons"])
        self.assertEqual((fact["status"],fact["reachedInputs"]),("mixed",2))
        self.assertEqual(fact["states"],[[0,0],[1,2]])
        self.assertIn("JavaScript"," ".join(fact["assumptions"]))
        self.assertEqual(read(),old)
        summary = _fact_summary(item)["facts"]["alias_events"]
        for field in ("bindingsAfter","bindingsBefore","ticket","lastBefore","lastAfter"):
            self.assertNotIn(field,summary)
        self.assertEqual(summary["states"],2)
        for v in (1,None,False):
            with self.assertRaises(ValueError):
                read(booleanInputs=v)
