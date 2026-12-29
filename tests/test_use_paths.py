"""Residual Java paths after one successful local write."""
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector


def facts(code, names="uses,use_paths"):
    source = "class Form { int size(boolean a, boolean b) { " + code + " } }"
    a = source.index("@")
    view = Inspector({"F.java": source.replace("@", "")})
    data = view.at("F.java", a, a + 1, facts=names)
    return data["facts"]


class UsePathTests(TestCase):
    def prove(self, code, direction, old="unknown"):
        answers = facts(code)
        self.assertEqual(answers["uses"]["status"], old)
        fact = answers["use_paths"]
        self.assertEqual(fact["status"], direction, fact)
        self.assertTrue(fact["complete"])
        self.assertEqual(bool(fact["firstUses"]), direction == "must")
        self.assertEqual(bool(fact["stops"]), direction == "never")
        return fact

    def test_exhaustive_returns_and_inconsistent_reads(self):
        p = self.prove("int @n=3; if(a) return n; if(!a) return n+1; return 0;", "must")
        self.assertEqual(len(p["firstUses"]), 2)
        self.prove("int @n=4; if(a && !a) return n; return 8;", "never")

    def test_test_before_write_and_after_write(self):
        self.prove("if(a) return 3; int @n=4; if(!a) return n; return 1;", "must")
        self.prove("if(!a) return 2; int @n=4; if(!a) return n; return 1;", "never")

    def test_overwrite_and_toggle(self):
        self.prove("int @n=2; if(a) n=3; a=!a; if(!a) return n; return 1;", "never")
        self.prove("int @n=1; if(!a) return n; a^=true; if(!a) return n; return 2;", "must")

    def test_joins_and_copies(self):
        self.prove("boolean c=b; int @n=3; if(c) return n; if(!b) return n; return 4;", "must")
        self.prove("int @n=3; if(a) b=true; else b=false; if(b!=a) return n; return 0;", "never")

    def test_exhaustion_returns_original_overapproximation(self):
        code = "int @n=4; if(a && !a) return n; return 8;"
        with patch("jstring.use_paths._MAX_STATES", 1):
            answers = facts(code)
            self.assertEqual(answers["uses"], answers["use_paths"])
            self.assertFalse(answers["use_paths"]["complete"])
        with patch("jstring.use_paths._MAX_SLOTS", 1):
            self.assertEqual(facts(code)["use_paths"]["status"], "unknown")

    def test_counterexample_survives_path_split(self):
        answer = facts("int @n=2; if(a && !a) return n+1; if(b) return n; return 2;")["use_paths"]
        self.assertEqual(answer["status"], "unknown")
        self.assertEqual(len(answer["firstUses"]), 1)
        self.assertTrue(answer["stops"])

    def test_loop_cycle_and_changing_guard(self):
        self.prove("int @n=2; while(a){a=false;} return n;", "must")
        answer = facts("int @n=2; while(a){a=b;} return n;")["use_paths"]
        self.assertEqual(answer["status"], "unknown")
        self.assertIn("cycle", {r["kind"] for r in answer["stops"]})

    def test_no_split_when_initial_cut_suffices(self):
        with patch("jstring.use_paths._Partition.collect", side_effect=AssertionError()):
            self.prove("int @n=4; return n;", "must", "must")
            self.prove("int @n=4; if(a) n=0; return 0;", "never", "never")
            answer = facts("int @n=4; if(a) return n; return 0;")["use_paths"]
            self.assertEqual(answer["status"], "unknown")

    def test_scope_and_calls(self):
        answer = facts("int @n=2; if(a) redraw(); if(!a) return n; return 1;")["use_paths"]
        self.assertFalse(answer["complete"])
        self.assertIsNone(answer["definition"])
        self.assertEqual(answer["firstUses"] + answer["stops"], [])
