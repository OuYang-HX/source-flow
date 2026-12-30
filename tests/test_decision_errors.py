import unittest
from contextvars import Context, copy_context

from jstring.decision_errors import (
    Exhausted,
    ExpectedIssue,
    InvalidInput,
    InvalidSource,
    Reason,
    Unsupported,
    is_strict,
    legacy_failure,
    strict_decisions,
)


class DecisionErrorsTest(unittest.TestCase):
    def test_reasons(self):
        self.assertEqual(len(Reason), 6)
        for reason in Reason:
            self.assertEqual(reason, reason.name.lower())
        for issue, reason in (
            (InvalidInput, Reason.INVALID_INPUT),
            (InvalidSource, Reason.INVALID_SOURCE),
            (Unsupported, Reason.UNSUPPORTED),
            (Exhausted, Reason.EXHAUSTED),
        ):
            exc = issue("detail")
            self.assertIsInstance(exc, ExpectedIssue)
            self.assertIsInstance(exc, ValueError)
            self.assertIs(exc.reason, reason)
            self.assertEqual(str(exc), "detail")

    def test_value_errors_keep_identity_in_strict_mode(self):
        for exc in (InvalidInput("bad input"), ValueError("unknown")):
            self.assertEqual(legacy_failure(exc), str(exc))
            with strict_decisions(), self.assertRaises(ValueError) as raised:
                legacy_failure(exc)
            self.assertIs(raised.exception, exc)

    def test_recursion(self):
        exc = RecursionError("runtime detail")
        self.assertEqual(legacy_failure(exc), "nesting limit exceeded")
        with strict_decisions(), self.assertRaises(Exhausted) as raised:
            legacy_failure(exc)
        self.assertEqual(str(raised.exception), "nesting limit exceeded")
        self.assertIs(raised.exception.__cause__, exc)

    def test_context_isolation_and_reset(self):
        self.assertFalse(is_strict())
        with strict_decisions():
            self.assertTrue(is_strict())
            self.assertFalse(Context().run(is_strict))
            saved = copy_context()
            with self.assertRaises(RuntimeError), strict_decisions():
                raise RuntimeError("nested")
            self.assertTrue(is_strict())
        self.assertFalse(is_strict())
        self.assertTrue(saved.run(is_strict))
        with self.assertRaises(RuntimeError), strict_decisions():
            raise RuntimeError("outer")
        self.assertFalse(is_strict())
