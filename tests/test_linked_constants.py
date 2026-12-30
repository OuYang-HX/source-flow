"""Snapshot-only Java links. All expressions are inert classroom arithmetic."""
import json
import os
import unittest
from unittest.mock import patch

from jstring import Inspector, Request
from jstring.contracts import parse


BASE = dict(members="declared", loops="structured", integers="java32")
FACT = "finite_assertions"
TERM = "public static final int N = 3;"


def board(body, *providers, header="", local="", parameter="flag"):
    text = (header + " class C { " + local + " void draw(boolean " + parameter + ") { " + body + " } }").encode()
    start = text.rindex(b"assert ")
    site = ("C.java", start, text.index(b";", start) + 1, FACT)
    sources = {"C.java": text}
    links = []
    for path, code in providers or [("P.java", "public class P {" + TERM + "}")]:
        raw = sources[path] = code.encode()
        start = raw.index(b"class ") + 6
        links.append(dict(file=path, start=start, end=start + len(raw[start:].split()[0].split(b"{")[0])))
    return sources, site, dict(BASE, providers=links)


def result(data):
    sources, site, req = data
    return Inspector(sources).decide(Request(*site, req))


class LinkedConstantTests(unittest.TestCase):
    def solved(self, data, failures=()):
        answer = result(data).to_dict()
        self.assertEqual(answer["reason"], "solved", answer)
        fact = answer["answer"]["facts"][FACT]
        self.assertTrue(fact["complete"])
        self.assertEqual(fact["enabled"]["failureRows"], list(failures))
        self.assertEqual(fact["disabled"]["failureRows"], [])
        self.assertTrue(any("explicit public" in a for a in fact["assumptions"]))
        for item in fact["evidence"]:
            bounds = item["byteOffset"]
            self.assertTrue(0 <= bounds["start"] < bounds["end"] <= len(data[0][item["file"]]))
        return fact

    def refused(self, data, reason="unsupported"):
        decision = result(data)
        self.assertEqual(decision.reason.value, reason, decision)
        reply = decision.to_dict()["answer"]
        if reply:
            fact = reply["facts"][FACT]
            self.assertFalse(fact["complete"])
            self.assertFalse(fact.get("evidence"))
            for mode in ("enabled", "disabled"):
                self.assertNotIn("failureRows", fact[mode])

    def test_same_package_and_explicit_import(self):
        code = """package colors; public final class P {
            private static final int N = 2;
            private static int shift(int i) { return i << N; }
            public static boolean test(int j) { return shift(j) == 12; }
            public static final String TAG = "ab" + N;
        }"""
        for prefix in ("package colors;", "package paper; import colors.P;"):
            data = board("int m = flag ? 3 : 4; assert P.test(m) && P.TAG.length() == 3;",
                         ("colors/P.java", code), header=prefix)
            fact = self.solved(data, (0,))
            rows = [i["role"] for i in fact["evidence"] if i["file"] == "colors/P.java"]
            self.assertCountEqual(rows, ["static helper"] * 2 + ["constant field"] * 2)

    def test_same_offsets_lexical_arguments_and_body(self):
        def spec(name, n):
            return name + ".java", ("public class " + name + " {public static final int N = " + n + ";"
                                    "public static int inc(int a) { return a + N; }}")
        data = board("int x = flag ? N : 0; assert P.inc(Q.inc(x)) == 7;",
                     spec("P", "1"), spec("Q", "2"), local="static final int N = 4;")
        fact = self.solved(data, (0,))
        self.assertEqual({i["file"] for i in fact["evidence"]}, {"C.java", "P.java", "Q.java"})
        data[2]["providers"].reverse()
        self.assertEqual(self.solved(data, (0,)), fact)

    def test_local_helper_and_multiple_visits(self):
        data = board("int i = 0; do { assert adjust(i) > 1 || flag; i++; } while(i < 4);",
                     local="private static int adjust(int n) { return P.N - n; }")
        fact = self.solved(data, (0,))
        self.assertEqual(fact["enabled"]["laterFailureWitness"]["visit"], 3)
        self.assertEqual(fact["disabled"]["visitCounts"], [4, 4])

    def test_unbound_private_and_foreign_names(self):
        for member, term in [
            ("private static final int N=2;", "P.N"),
            ("private static int f(){return 1;}", "P.f()"),
            ("public static int f(){return f();}", "P.f()"),
            ("public static final int N=P.N;", "P.N"),
            ("public static final int N=C.K;", "P.N"),
            ("public static final int N=K;", "P.N"),
            ("public static int f(){return Q.N;}", "P.f()"),
            ("public static int f(){return 1/0;}", "P.f()"),
            ("public static int f(int n){return n;}", "P.f(flag)"),
            ("public static int f(int P){return P;}", "P.f(1)"),
            ("public static final int N=2;", "P.M"),
        ]:
            with self.subTest(member=member, term=term):
                self.refused(board("assert " + term + " > 0;", ("P.java", "public class P {" + member + "}"),
                                   ("Q.java", "public class Q {" + TERM + "}"), local="static final int K=1;"))

    def test_shadowing_and_ambiguous_bindings(self):
        for extra in (dict(local="final int P=1;"), dict(parameter="P"), dict(header="import a.P;"),
                      dict(header="import a.*;"), dict(header="class X {}")):
            self.refused(board("assert P.N == 3;", **extra))
        self.refused(board("int P=0; assert P.N == 3;"))
        self.refused(board("assert f(1)==3;", local="static int f(int P){ return P.N; }"))
        code = "public class P {" + TERM + "}"
        self.refused(board("assert P.N==3;", ("Q.java", code)))
        self.refused(board("assert P.N==3;", ("a/P.java", code), ("b/P.java", code)))
        self.refused(board("assert K==3;", local="static final int K=P.N;"))

    def test_options_require_supplied_distinct_exact_anchors(self):
        files, site, req = board("assert P.N == 3;")
        a, = req["providers"]
        view = Inspector(files)
        for arr in [[], [a, a], [a] * 5, [dict(a, file="C.java")], [dict(a, file="X.java")],
                    [dict(a, end=a["end"] + 1)], [dict(a, start=True)], [dict(a, extra="")],
                    [dict(a, start=files["P.java"].index(b"N"), end=files["P.java"].index(b"N") + 1)]]:
            with self.subTest(arr=arr):
                choice = dict(req, providers=arr)
                self.assertEqual(view.decide(Request(*site, choice)).reason.value, "invalid_input")
        for bad in (dict(req, members="private"), {k: v for k, v in req.items() if k != "integers"}):
            self.assertEqual(view.decide(Request(*site, bad)).reason.value, "invalid_input")
        self.assertEqual(parse(json.dumps(req))["providers"][0]["file"], os.path.abspath("P.java"))

    def test_proof_belongs_to_reached_reads(self):
        fields = ("private static final int X=3; private static final int Y=X+2;"
                  "public static final int N=X+Y; public static final boolean B=true || N<0;")
        provider = ("P.java", "public class P {" + fields + "}")
        for text, count in [("true || P.N==0", 0), ("P.N==8", 3), ("P.B", 1), ("P.B && P.N==8", 4)]:
            with self.subTest(text=text):
                data = board("assert " + text + ";", provider)
                fact = self.solved(data)
                self.assertEqual(sum(i["file"] == "P.java" for i in fact["evidence"]), count)
        for text, count in [("true || N==0", 0), ("N==8", 3), ("B", 1), ("B && N==8", 4)]:
            data = board("assert " + text + ";", local=fields)
            data[2].pop("providers")
            fact = result(data).to_dict()["answer"]["facts"][FACT]
            self.assertEqual(fact["status"], "solved")
            self.assertEqual(sum(i["role"] == "constant field" for i in fact["evidence"]), count)

    def test_budget_and_diagnostics(self):
        self.refused(board("assert P.N==3;", ("P.java", "public class P {" + TERM + "}" + " " * 65536)),
                     "exhausted")
        with patch("jstring.linked_constants.build", side_effect=RuntimeError("broken link")):
            with self.assertRaisesRegex(RuntimeError, "broken link"):
                result(board("assert P.N == 3;"))

    def test_snapshot_and_request_isolation(self):
        files, site, options = board("assert P.N == 3;")
        view = Inspector(files)
        choices = [BASE, options, None, options, BASE]
        rows = view.decide_many([Request(*site, a) for a in choices])
        self.assertEqual([r.reason.value for r in rows], ["unsupported", "solved", "unsupported",
                                                         "solved", "unsupported"])
        options["providers"][0]["file"] = "Nowhere.java"
        self.assertEqual(view.decide(Request(*site, options)).reason.value, "invalid_input")
        self.assertEqual(rows[0].to_dict(), rows[4].to_dict())
        self.assertEqual(rows[1].to_dict(), rows[3].to_dict())
        other = board("assert P.N == 3;", ("P.java", "public class P {" + TERM.replace("3", "4") + "}"))
        self.solved(other, (0, 1))
