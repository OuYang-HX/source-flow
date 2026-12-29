"""Oracle and scorer checks only. No parser, program under test or Java runtime."""
from collections import Counter
import unittest

from evaluation.quality import repeated_guards as q


class RepeatedGuardTruthTest(unittest.TestCase):
    def test_correlation_and_lexical_first_position(self):
        expression = ("||", ("&&", "a", "x"), ("&&", ("!", "a"), "x"))
        case = q._case("check", (q._MARK, ("return", expression)), ("a",))
        body = case["source"]
        sites = [i for i, ch in enumerate(body) if ch == "x" and i > case["selected"][0]]
        self.assertEqual(case["label"], "must")
        self.assertEqual(case["paths"], [("read", i, i + 1) for i in reversed(sites)])
        self.assertEqual(len(sites), 2)

    def test_independent_parameters(self):
        lead = ("==", "a", "b")
        case = q._case("check", (q._MARK, q._if(lead, q._KILL), q._READ), ("a", "b"))
        self.assertEqual(case["label"], "mixed")
        self.assertEqual([p[0] for p in case["paths"]], ["overwrite", "read", "read", "overwrite"])

    def test_reassignment_has_new_value(self):
        plan = (q._MARK, q._if("a", q._READ), ("set", "a", ("!", "a")), q._if("a", q._READ), q._END)
        case = q._case("check", plan, ("a",))
        self.assertEqual(case["label"], "must")
        self.assertEqual(len(case["events"]), 2)

    def test_selected_rhs_is_before_the_clock(self):
        prefix = (("let", "x", "a"), ("assign-selected", "x", ("!", "x")))
        case = q._case("check", (*prefix, q._END), ("a",))
        self.assertEqual(case["label"], "never")
        self.assertNotEqual(case["selected"], case["declaration"])
        case = q._case("check", (*prefix, ("set", "x", ("||", "a", "x")), q._READ), ("a",))
        self.assertEqual([p[0] for p in case["paths"]], ["read", "overwrite"])
        self.assertLess(case["paths"][0][1], case["source"].rindex("x"))

    def test_cycles_require_repeated_full_state(self):
        loop = ("while", "a", (("set", "b", ("!", "b")), q._if("b", ("break",))))
        case = q._case("check", (q._MARK, loop, q._READ), ("a", "b"))
        self.assertEqual(case["label"], "must")
        loop = ("while", "a", (("set", "b", ("!", "b")), ("continue",)))
        case = q._case("check", (q._MARK, loop, q._READ), ("a", "b"))
        self.assertEqual([p[0] for p in case["paths"]], ["read", "read", "cycle", "cycle"])
        _, lo, hi = case["paths"][-1]
        self.assertEqual(case["source"][lo:hi], "(a)")

    def test_only_completed_stores(self):
        plan = (q._if("a", q._END), q._MARK, q._if("a", q._READ), q._END)
        case = q._case("check", plan, ("a",))
        self.assertEqual(case["label"], "never")
        self.assertEqual([p[0] for p in case["paths"]], ["exit", "bypass"])

    def test_disjoint_scopes_and_shared_exit(self):
        plan = (("scope", None, (q._MARK, q._if("a", q._END))),
                ("scope", None, (("let", "sibling", False), ("return", "sibling"))))
        case = q._case("check", plan, ("a",))
        self.assertEqual(case["source"].count("boolean x"), 2)
        self.assertEqual(case["label"], "never")
        self.assertEqual(len(case["events"]), 2)
        self.assertEqual(q._expected(case), {("exit", None, None)})

    def test_extra_missing_and_opaque_are_separate(self):
        case = q._case("check", (q._MARK, q._if("a", q._READ), q._END), ("a",))
        truth = q._expected(case)
        self.assertEqual(q._score(case, "unknown", truth)[:2], ("mixedOpen", "exact"))
        extra = {("read", 0, 1)}
        self.assertEqual(q._score(case, "unknown", truth | extra)[1], "superset")
        self.assertEqual(q._score(case, "must", truth - {("exit", None, None)})[:2],
                         ("contradiction", "missing"))
        self.assertEqual(q._score(case, "unknown", None)[:2], ("mixedOpaque", "opaque"))

    def test_frozen_inputs(self):
        report = q.freeze()
        self.assertEqual(report["inputsSha256"], "91afe1a7b3f99fa627d504cfa58f12b289269143b50d59c311aa1221a33439d1")
        self.assertEqual((report["cases"], report["paths"], report["bypass"]), (184, 2088, 64))
        self.assertEqual(report["labels"], Counter(must=50, never=44, mixed=90))


if __name__ == "__main__":
    unittest.main()
