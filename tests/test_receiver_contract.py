"""Use only structural receiver identity. No inference about lifetime or validity."""
import json
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Reason, Request
from jstring.review import review
from jstring.review_context import context_json
from tests.test_review_contract import record

FACT = "receiver_identity"
OPTION = {"model": "cpp-this"}
FILE = "Card.cpp"
SOURCE = "struct Ink { void print(Ink*); void show(){Ink *p = this; print(p);} };"


def select(source=SOURCE, contract=OPTION):
    start = source.rindex("p)")
    return Inspector({FILE: source}).decide(Request(FILE, start, start+1, FACT, contract))


class ReceiverContract(TestCase):
    def test_form_and_decisions(self):
        self.assertEqual(select().answer["facts"][FACT]["comparison"], "same")
        other = SOURCE.replace("Ink *p = this;", "Ink tile; Ink *p = &tile;")
        self.assertEqual(select(other).answer["facts"][FACT]["comparison"], "distinct")
        self.assertEqual(select(SOURCE.replace("print(p)", "adjust(p); print(p)")).reason, Reason.UNSUPPORTED)
        for bad in ({}, None, {"model": False}, {"model": "this"}, dict(OPTION, assume=True)):
            self.assertEqual(select(contract=bad).reason, Reason.INVALID_INPUT)
        with patch("jstring.receiver_identity.describe", side_effect=ValueError("bug")):
            with self.assertRaisesRegex(ValueError, "bug"):
                select()

    def test_context_omits_bindings_and_exposes_conditions(self):
        data = {FILE: SOURCE.encode()}
        records = [record(FILE, SOURCE, "p")]
        report = review(data, data, records, before_records=records, captures="X", facts=FACT, contract=OPTION)
        fact = json.loads(context_json(report))["items"][0]["after"]["facts"][FACT]
        self.assertTrue(fact["conditional"])
        self.assertEqual(fact["comparison"], "same")
        self.assertGreater(fact["evidenceCount"], 1)
        self.assertNotIn("evidence", fact)
