"""Exercise the public contract and byte positions on inert drawing lessons."""
import re
import unittest

from jstring import Inspector


def query(ext, text):
    raw = text.encode()
    file = "palette." + ext
    view = Inspector({file: raw})
    spans = [dict(start=m.start(), end=m.end()) for m in re.finditer(rb"dot\(\)", raw)]
    first = spans[0]
    node = view.evaluator.exact_node(file, first["start"], first["end"])
    assert node, view.evaluator.source_error(file)
    while node.type not in {"function_definition", "function_declaration", "method_declaration",
                            "function_item"}:
        node = node.parent

    def assess(limit=1, sites=spans, selected=node.byte_range):
        return view.assess(file, *selected, fact="call_totals",
                           contract={"maximum": limit, "sites": sites})["facts"]["call_totals"]

    return view, file, node, spans, assess


class CallContract(unittest.TestCase):
    def test_total_for_complementary_paths(self):
        declarations = {
            "js": "function paint(a)", "ts": "function paint(a:boolean):void",
            "tsx": "function paint(a:boolean)", "ets": "function paint(a:boolean):void",
            "go": "package art\nfunc paint(a bool)", "rs": "fn paint(a:bool)",
            "c": "void dot(void);\nvoid paint(_Bool a)",
            "cpp": "void dot(void);\nvoid paint(bool a)",
            "java": "class Art { void paint(boolean a)",
        }
        for ext, header in declarations.items():
            with self.subTest(ext=ext):
                text = "// 画\n" + header + " {\nif (a) { dot(); }\nif (!a) { dot(); }\n}\n"
                if ext == "java":
                    text += "void dot( ) {} }\n"
                view, file, node, spans, assess = query(ext, text)
                result = assess("1")
                self.assertTrue(result["complete"], result)
                self.assertEqual((result["minCount"], result["maxCount"], result["comparison"]),
                                 ("1", "1", "within-limit"))
                self.assertEqual(assess(0)["comparison"], "over-limit")
                self.assertEqual(assess(0, spans[:1])["comparison"], "crosses-limit")
                self.assertEqual(assess(1, spans[::-1])["minCount"], "1")
                self.assertEqual({tuple(r["byteOffset"].values()) for r in result["evidence"]
                                  if r["role"] == "call"}, {(s["start"], s["end"]) for s in spans})
                empty = view.at(file, *node.byte_range, facts="call_totals")["facts"]["call_totals"]
                self.assertFalse(empty["complete"])
                self.assertEqual(empty["comparison"], "unknown")

    def test_python_transfers_and_headers(self):
        for text in ("def paint(dot):\n    # label\r    return\n    dot()\n",
                     "# coding: unicode_escape\ndef paint(dot):\n    # label\\n    return\n    dot()\n"):
            view, file, node, sites, assess = query("py", text)
            fact = assess()
            self.assertFalse(fact["complete"])
            self.assertEqual(fact["comparison"], "unknown")
            single = view.at(file, **sites[0], facts="invocations")["facts"]["invocations"]
            self.assertFalse(single["complete"])
        _, _, _, _, assess = query("py", "# coding: utf-8\r\ndef paint(dot):\r\n    return\r\n    dot()\r\n")
        self.assertEqual(assess(0)["maxCount"], "0")

    def test_invalid_contract_vs_unresolved_selection(self):
        _, _, node, sites, assess = query("py", "def paint(dot):\n    dot()\n")
        for invalid in ([], sites * 2, sites * 17, [dict(start=True, end=5)],
                        [dict(start=1, end=5, label="extra")]):
            with self.assertRaises(ValueError):
                assess(sites=invalid)
        for invalid in (-1, True, "01", "+1", "1" * 79, 1.0):
            with self.assertRaises(ValueError):
                assess(invalid)
        for item in (assess(sites=[dict(start=1, end=3)]),
                     assess(selected=(1, node.end_byte)), assess(selected=(0, 0))):
            self.assertFalse(item["complete"])
            self.assertEqual(item["comparison"], "unknown")
            self.assertTrue(item["reasons"])
            self.assertNotIn("minCount", item)

    def test_bounded_evidence_on_portable_path(self):
        for other, complete in ((63, True), (64, False)):
            _, _, _, _, assess = query("js", "function draw(){dot();" + "line();" * other + "}\n")
            result = assess()
            self.assertEqual(result["complete"], complete, result)
            self.assertLessEqual(len(result["evidence"]), 64)
            if not complete:
                self.assertNotIn("maxCount", result)
                self.assertEqual(result["comparison"], "unknown")
