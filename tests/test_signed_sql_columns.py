"""Check signed integer tokens on both sides of column selection."""
from unittest import TestCase

from jstring import Reason
from tests.test_result_column import result


class SignedResultColumns(TestCase):
    def test_sign_is_part_of_a_literal(self):
        for token, value in (("-13", -13), ("+21", 21), ("-0", 0), ("+0", 0),
                             ("-21 / 5", -4), ("1 * -2", -2), ("(+12)", 12)):
            with self.subTest(token=token):
                source = "SELECT -5 AS shade, " + token + " AS width;"
                for selected, index, expected in ((token, 2, value), ("-5 AS shade", 1, -5)):
                    reply = result(source, selected)
                    self.assertEqual(reply.reason, Reason.SOLVED, reply.diagnostics)
                    fact = reply.answer["facts"]["sql_logic"]
                    self.assertEqual((fact["value"], fact["ordinal"]), (expected, index))

    def test_malformed_or_unmodelled_sibling_fails_closed(self):
        for tail in ("-4abc", "-4AS width", "-4.5", "-4e0", "+9_000",
                     "-9007199254740992", "+2AND 4", "-2 /* inner */ AS height"):
            with self.subTest(tail=tail):
                reply = result("SELECT 3, " + tail + ";", "3")
                self.assertNotEqual(reply.reason, Reason.SOLVED)
