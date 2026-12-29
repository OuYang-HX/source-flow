"""Synthetic protocol tests only. No PMD fixture or engine prediction required."""
from copy import deepcopy
import unittest

from evaluation.quality import public_java_writes as trial


def _case(java, count=0, lines="", title="Local flow", *, option="", disabled=False):
    flag = ' disabled="true"' if disabled else ""
    prop = f'<rule-property name="reportUnusedVariables">{option}</rule-property>' if option else ""
    positions = f"<expected-linenumbers>{lines}</expected-linenumbers>" if lines else ""
    return (f"<test-code{flag}><description>{title}</description>{prop}"
            f"<expected-problems>{count}</expected-problems>{positions}"
            f"<code><![CDATA[\n{java}\n]]></code></test-code>")


def _inventory(*cases):
    return trial.inventory(('<test-data xmlns="http://pmd.sourceforge.net/rule-tests">'
                            + "".join(cases) + "</test-data>").encode())


_CLASS = """    class Page {
        int size(boolean tall) {
            int inset = 3; // annotation
            if (tall) inset = 4;
            return inset;
        }
    }"""


class PublicJavaWritesProtocol(unittest.TestCase):
    def test_options_are_not_exposed_to_prediction(self):
        inputs, labels = _inventory(_case(_CLASS, 1, "3", option="true"), _case(_CLASS))
        self.assertEqual(len(inputs), 1)
        self.assertEqual(len(labels), 2)
        row = inputs[0]
        self.assertEqual(set(row), {"key", "source", "sites"})
        self.assertNotIn("annotation", row["source"])
        self.assertNotIn("reportUnusedVariables", row["source"])
        self.assertEqual([s["line"] for s in row["sites"]], [3, 4])
        for site in row["sites"]:
            a, b = site["span"]
            self.assertEqual(row["source"].encode()[a:b], b"inset")
        self.assertEqual(labels[0]["options"], {"reportUnusedVariables": "true"})
        self.assertEqual(labels[0]["key"], labels[1]["key"])

    def test_comment_nodes_are_not_active_labels(self):
        item = _case(_CLASS, 1, "3").replace("<code>", "<!-- <expected-problems>9</expected-problems> -->"
            "<expected-messages><message>expected</message><!-- <message>old</message> --></expected-messages><code>")
        _, labels = _inventory(item)
        self.assertEqual(labels[0]["expected"], 1)
        self.assertTrue(labels[0]["messages"])

    def test_filters_preserve_order_and_reason(self):
        cases = [_case(_CLASS, disabled=True), _case(_CLASS, title="Example #453"),
                 "<!-- https://example.org/ -->" + _case(_CLASS), _case("import view.Tile; " + _CLASS),
                 _case(_CLASS.replace("return inset;", "return other(inset);")),
                 _case(_CLASS.replace("return inset;", "return unavailable;")),
                 _case(_CLASS.replace("class Page {", "class Page { int field;"))]
        inputs, labels = _inventory(*cases)
        self.assertEqual(inputs, [])
        self.assertEqual([x["case"] for x in labels], list(range(1, len(cases) + 1)))
        self.assertEqual([x["excluded"] for x in labels],
                         ["disabled", "provenance-or-context", "provenance-or-context", "nonlocal-or-complex-source",
                          "outside-local-grammar", "external-or-unresolved-name", "outside-local-grammar"])

    def test_loop_writes_and_ambiguous_lines(self):
        body = "class Layout { int gap() { int gap = 2; while (gap > 0) gap--; return gap; } }"
        inputs, labels = _inventory(_case(body, 1, "1"))
        self.assertEqual([s["form"] for s in inputs[0]["sites"]], ["initializer", "update"])
        observation = trial._observe(labels[0], ["must", "never"])
        self.assertEqual(observation["scene"], "report")
        self.assertEqual(observation["diagnostics"], [dict(line=1, outcome="ambiguous")])

    def test_no_write_or_location_and_silent_cases(self):
        _, labels = _inventory(_case(_CLASS, 1, "2"), _case(_CLASS, 2), _case(_CLASS),
                               _case("class Frame { int gap(int size) { return size; } }"))
        first, second, third = [trial._observe(row, ["never", "must"]) for row in labels[:3]]
        self.assertEqual(first["diagnostics"], [dict(line=2, outcome="no-write")])
        self.assertEqual(first["additionalLines"], [3])
        self.assertEqual((second["unlocated"], second["additionalLines"]), (2, []))
        self.assertEqual((third["positive"], third["scene"]), (False, "report"))
        self.assertEqual(trial._observe(labels[-1], [])["scene"], "no-write")
        for values in (["must", "may"], ["unknown"], ["mixed", "must"]):
            self.assertEqual(trial._scene(values), "unresolved")
        self.assertEqual(trial._scene(["must"]), "all-must")
        self.assertEqual(trial._scene(["invalid", "never"]), "error")

    def test_projection_and_repeat(self):
        site = dict(line=4, span=[10, 12])
        source = dict(file=trial.FILE, line=4, byteOffset=dict(start=10, end=12))
        first = dict(span=site["span"], answer=dict(complete=True, status="must", definition=source))
        self.assertEqual(trial.project("uses", site, first), "must")
        changed = deepcopy(first)
        changed["answer"]["definition"]["line"] += 1
        self.assertEqual(trial.project("uses", site, changed), "wrong-anchor")
        row = dict(key="page", first=[first], repeat=[changed])
        observed = trial._projections("uses", {"page": [site]}, [row])
        self.assertEqual(observed, {"page": ["unstable"]})
        self.assertEqual(trial.project("obligations", site, dict(answer=dict(
            complete=True, status="may", definitions=[dict(status="may")]))), "may")
        for bad in ([], [dict(row, key="other")], [dict(row, first=[])], [dict(row, repeat=[])]):
            with self.assertRaises(ValueError):
                trial._projections("uses", {"page": [site]}, bad)

    def test_protocol_refuses_malformed_inputs(self):
        with self.assertRaises(ValueError):
            _inventory(_case(_CLASS, 2, "3"))
        with self.assertRaises(ValueError):
            trial.inventory(b"<!DOCTYPE exercise><exercise/>")
        with self.assertRaises(ValueError):
            trial.predict([])
        with self.assertRaises(ValueError):
            trial.score([], {})


if __name__ == "__main__":
    unittest.main()
