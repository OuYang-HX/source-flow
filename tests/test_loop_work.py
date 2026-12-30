"""Independent tests of symbolic counts, explicit budgets and review boundaries."""
import json
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Reason, Request
from jstring.inspection import select_facts
from jstring.review import _Site
from jstring.review_context import _fact_summary
from jstring.loop_syntax import recognize


NAME = "loop_work"
TRIANGLE = "for (int i=0; i<n; ++i) { for (int j=0; j<=i; ++j) { int dot=j; } }"


def example(loop=TRIANGLE, prefix="", tail=""):
    code = ("class Board {" + prefix + " private static void draw(int n) {" +
            loop + "}" + tail + " }").encode()
    start = code.index(loop.encode())
    return Inspector({"B.java": code}), ("B.java", start, start+len(loop.encode()), NAME)


def fact(decision):
    return decision.answer["facts"][NAME]


class LoopWorkTest(TestCase):
    def test_one_formula_many_contracts(self):
        view, key = example(prefix="/* 画 */ int w; ", tail=" void unrelated() {}")
        with patch("jstring.loop_work.recognize", wraps=recognize) as parse:
            requests = [Request(*key), Request(*key, dict(size=7, maximum="28")),
                        Request(*key, dict(size=7, maximum=27)), Request(*key, dict(size=0, maximum=0))]
            result = view.decide_many(requests)
            self.assertEqual(parse.call_count, 1)
        self.assertIsNone(view._dataflow)
        self.assertIsNone(view._resolver)
        self.assertNotIn(NAME, select_facts("all"))
        self.assertIn(NAME, select_facts("full"))
        self.assertEqual([d.reason for d in result], [Reason.SOLVED] * 4)
        symbolic = fact(result[0])
        self.assertEqual(symbolic["coefficients"], ["0", "1", "1"])
        self.assertEqual((symbolic["depth"], symbolic["degree"]), (2, 2))
        self.assertEqual(symbolic["basis"], "binomial")
        self.assertEqual([fact(d).get("count") for d in result], [None, "28", "28", "0"])
        self.assertEqual([fact(d)["comparison"] for d in result],
                         ["unrequested", "within", "exceeded", "within"])
        self.assertEqual(view.at(*key[:3], facts=NAME)["facts"][NAME], symbolic)
        self.assertEqual(view.assess(*key[:3], fact=NAME, contract=dict(size=7, maximum=27)),
                         result[2].answer)
        self.assertEqual(symbolic["evidence"][0]["byteOffset"], dict(start=key[1], end=key[2]))
        outer, inner = symbolic["evidence"]
        self.assertEqual((outer["bound"], inner["bound"], inner["dependsOn"]), ("input", "index", 0))
        self.assertFalse(outer["inclusive"])
        self.assertTrue(inner["inclusive"])
        symbolic["coefficients"].clear()
        symbolic["evidence"][0]["byteOffset"].clear()
        self.assertEqual(fact(view.decide(requests[0]))["coefficients"], ["0", "1", "1"])
        self.assertTrue(fact(result[1])["evidence"][0]["byteOffset"])

    def test_many_iterations_never_unroll(self):
        head = "".join(f"for(int {v}=0;{v}<=n;++{v}){{" for v in "abcdef")
        view, key = example(head+"}"*6)
        limit = (10**6+1)**6
        for value in (limit-1, limit, limit+1):
            reply = fact(view.decide(Request(*key, dict(size=10**6, maximum=str(value)))))
            self.assertEqual(reply["count"], str(limit))
            self.assertEqual(reply["comparison"], "within" if value >= limit else "exceeded")
            self.assertEqual(reply["degree"], 6)

    def test_input_and_abstention_categories(self):
        view, key = example()
        bad = [dict(size=size, maximum=0) for size in (True, -1, 10**6+1, "4")]
        bad += [dict(size=1, maximum=x) for x in (False, "01", -1, "-2", "1"*79, "０")]
        bad += [dict(size=1, maximum=0, extra="bad"), dict(size=3), {}, []]
        self.assertEqual([d.reason for d in view.decide_many(Request(*key, row) for row in bad)],
                         [Reason.INVALID_INPUT] * len(bad))
        for loop, expected in ((TRIANGLE.replace("int dot=j;", "break;"), Reason.UNSUPPORTED),
                               (TRIANGLE + " /*" + "x"*66000 + "*/", Reason.INVALID_INPUT),
                               (TRIANGLE.replace("int dot=j;", "/*" + "x"*66000 + "*/"), Reason.EXHAUSTED)):
            v, k = example(loop)
            for contract in (None, dict(size=3, maximum=0)):
                decision = v.decide(Request(*k, contract))
                self.assertEqual(decision.reason, expected)
                self.assertTrue(decision.diagnostics)
                if decision.answer is not None:
                    self.assertFalse(fact(decision)["complete"])
                    self.assertNotIn("count", fact(decision))
                    self.assertEqual(fact(decision)["comparison"], "unknown")
        with patch("jstring.loop_work.recognize", side_effect=ValueError("solver defect")):
            with self.assertRaisesRegex(ValueError, "solver defect"):
                view.decide(Request(*key, dict(size=2, maximum=10)))

    def test_small_native_domain_and_other_syntax(self):
        for ext in ("c", "cpp"):
            text = "void dots(int n){" + TRIANGLE + "}"
            name = "board." + ext
            start = text.index("for")
            v = Inspector({name: text})
            a, b = v.decide_many([Request(name, start, start+len(TRIANGLE), NAME,
                                         dict(size=size, maximum=0)) for size in (32766, 32767)])
            self.assertEqual(fact(a)["domain"]["max"], 32766)
            self.assertEqual(fact(a)["count"], str(32766*32767//2))
            self.assertEqual(b.reason, Reason.INVALID_INPUT)
        v = Inspector({"point.sql": "SELECT 1;"})
        self.assertEqual(v.decide(Request("point.sql", 7, 8, NAME)).reason, Reason.UNSUPPORTED)

    def test_values_are_opt_in(self):
        view, key = example()
        answer = view.decide(Request(*key, dict(size=28, maximum=0))).answer
        site = _Site(key[0], None, "loop", key[1:3], key[1:3], line=1,
                     names=("Board", "draw"), language="java", facts=answer["facts"])
        for trace in (site.render(False), _fact_summary(site.render(True))):
            fact_ = trace["facts"][NAME]
            self.assertNotIn("coefficients", fact_)
            self.assertNotIn("count", fact_)
            self.assertNotIn("totalCoefficients", fact_)
            self.assertNotIn("totalCount", fact_)
            self.assertEqual(fact_["comparison"], "exceeded")
            self.assertNotIn("406", json.dumps(trace))
        self.assertEqual(site.render(True)["facts"][NAME]["count"], "406")

    def test_changed_snapshot_refreshes_rule(self):
        view, key = example()
        old = view.decide(Request(*key, dict(size=8, maximum=30)))
        edited, _ = example(TRIANGLE.replace("<=i", "< n"))
        new = view.updated({"B.java": edited.evaluator._data["B.java"]})
        self.assertEqual(fact(new.decide(Request(*key, dict(size=8, maximum=30))))["count"], "64")
        self.assertEqual(fact(old)["count"], "36")

    def test_empty_inner_body_still_has_outer_work(self):
        loop = TRIANGLE.replace("j<=i", "j<0")
        view, key = example(loop)
        requests = [Request(*key, item) for item in [
            {"maxDegree": 0}, {"maxDegree": 1}, {"size": 12, "maximum": 0},
            {"maxDegree": True}, {"maxDegree": 7}, {"maxDegree": 0, "maximum": 3}]]
        a, b, c, *bad = view.decide_many(requests)
        self.assertEqual([v.reason for v in bad], [Reason.INVALID_INPUT] * 3)
        self.assertEqual((fact(a)["degree"], fact(a)["totalDegree"]), (0, 1))
        self.assertEqual((fact(a)["metric"], fact(a)["comparison"]), ("total-degree", "exceeded"))
        self.assertEqual(fact(b)["comparison"], "within")
        self.assertEqual(fact(c)["comparison"], "within")
        self.assertEqual((fact(c)["count"], fact(c)["totalCount"]), ("0", "12"))
        self.assertEqual(fact(c)["coefficients"], ["0"])
        self.assertEqual(fact(c)["totalCoefficients"], ["0", "1"])

    def test_other_units_outside_selected_function(self):
        loop = "for(let i=0;i<n;i++){}"
        source = ("//" + "x"*70000 + "\nfunction outside(){return 42;}\nfunction draw(n){" +
                   loop + "}").encode()
        start = source.index(b"for")
        view = Inspector({"picture.js": source})
        result = fact(view.decide(Request("picture.js", start, start+len(loop), NAME, {"maxDegree": 1})))
        self.assertEqual((result["totalDegree"], result["comparison"]), (1, "within"))
        self.assertIn("primitive Number argument", result["assumptions"])
