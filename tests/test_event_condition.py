"""Parse-only drawing lessons for Boolean condition comparisons."""
import unittest
from importlib.util import find_spec

from jstring import Inspector


def query(ext, source, target, *, marker="paint()", row=(1, 1), view=None, **options):
    file = "Canvas." + ext
    view = view or Inspector({file: source})
    data = source.encode()
    start = data.index(marker.encode())
    spec = dict(events=[dict(start=start, end=start + len(marker.encode()), next=list(row))],
                phase="before", comparison="condition", allowed=[1], initial=0)
    spec.update(options)
    offset = data.index(target.encode())
    return view.assess(file, offset, offset + len(target.encode()), fact="guarded_events",
                       contract=spec)["facts"]["guarded_events"]


class ConditionTests(unittest.TestCase):
    def test_languages(self):
        body = "if (ink) {paint();} if (ink && !dry || ink == dry && ink) {draw();}"
        target = body[body.rindex("if"):]
        samples = {
            "java": "class Canvas {void art(boolean ink, boolean dry) {%s}}" % body,
            "c": "void art(_Bool ink, _Bool dry) {%s}" % body,
            "cpp": "void art(bool ink, bool dry) {%s}" % body,
            "js": "function art(ink, dry) {%s}" % body,
            "go": "package canvas\nfunc art(ink bool, dry bool) {%s}" % body.replace("} if", "}; if"),
            "rs": "fn art(ink: bool, dry: bool) {%s}" % body,
            "py": "def art(ink: bool, dry: bool):\n    if ink: paint()\n    if ink and not dry or ink == dry and ink: draw()",
        }
        for ext in ("ts", "tsx", "ets"):
            samples[ext] = "function art(ink: boolean, dry: boolean) {%s}" % body
        for ext, source in samples.items():
            with self.subTest(ext=ext):
                if ext == "ets" and not find_spec("tree_sitter_arkts"):
                    self.skipTest("optional ArkTS grammar")
                selected = target if ext != "py" else source[source.rindex("if"):]
                result = query(ext, source, selected, **({"booleanInputs": True} if ext == "js" else {}))
                self.assertEqual(result["status"], "all", result)
                self.assertEqual(result["reachedInputs"], 4)
                self.assertEqual(result["comparison"], "condition")
                span = result["target"]["byteOffset"]
                self.assertEqual(source[span["start"]:span["end"]], selected)
                site = result["conditionSite"]
                self.assertEqual(site["block"], result["target"]["block"])
                self.assertLess(site["byteOffset"]["end"], span["end"])
                self.assertEqual(len(result["witnesses"]), 2)
                for w in result["witnesses"]:
                    self.assertEqual(w["condition"], w["inputs"][0])
                    self.assertEqual(w["before"], w["after"])
                    self.assertTrue(w["matches"])
                    self.assertEqual(w["blocks"][-1], site["block"])
                    self.assertEqual(w["supportCount"], 2)

    def test_repeat_split_and_early_exit(self):
        source = ("def art(ink: bool, dry: bool, stop: bool):\n"
                  "    if stop: return\n    while ink:\n        if dry: draw()\n        paint()")
        result = query("py", source, "if dry: draw()", row=(1, 0))
        self.assertEqual(result["status"], "mixed", result)
        self.assertEqual((result["inputCount"], result["reachedInputs"]), (8, 2))
        rows = result["witnesses"]
        self.assertEqual({(w["before"], w["condition"], w["repeated"]) for w in rows},
                         {(s, c, r) for s, r in ((0, False), (1, True), (0, True)) for c in (True, False)})
        for w in rows:
            self.assertEqual(w["supportCount"], 1)
            self.assertEqual(w["inputs"], [True, w["condition"], False])
            self.assertEqual(w["matches"], bool(w["before"]) == w["condition"])
            self.assertEqual(w["repeated"], w["blocks"].count(w["blocks"][-1]) > 1)

    def test_refusals_and_limits(self):
        target = "if ink: draw()"
        source = "def art(ink: bool):\n    paint()\n    " + target
        for text, selected, marker in (
            (source, "draw()", "paint()"),
            (source.replace("paint()", "paint(ink)"), target, "paint(ink)"),
            (source.replace("paint()", "pen = 1"), target, "pen = 1"),
            (source.replace("ink: bool", ", ".join(c + ": bool" for c in "abcdef") + ", ink: bool"), target, "paint()"),
            (source.replace("if ink", "if wet()"), "if wet(): draw()", "paint()"),
        ):
            answer = query("py", text, selected, marker=marker)
            self.assertFalse(answer["complete"])
            self.assertIsNone(answer["conditionSite"])
            self.assertEqual(answer["witnesses"], [])
        for options in (dict(phase="after"), dict(comparison="other")):
            with self.assertRaises(ValueError):
                query("py", source, target, **options)
        self.assertFalse(query("js", "function art(ink){paint(); if(ink){draw();}}",
                               "if(ink){draw();}")["complete"])

    def test_none_and_unreachable(self):
        source = "def art(ink: bool):\n    if ink: paint()\n    if not ink: draw()"
        target = "if not ink: draw()"
        self.assertEqual(query("py", source, target)["status"], "none")
        result = query("py", source.replace(target, "return\n    " + target), target)
        self.assertEqual(result["status"], "unreachable")
        self.assertEqual(result["reachedInputs"], 0)
        self.assertEqual(result["witnesses"], [])

    def test_same_view_contract_isolation(self):
        source = "fn art(ink: bool) {paint(); if ink == true {draw();}}"
        view = Inspector({"Canvas.rs": source})
        target = "if ink == true {draw();}"
        result = query("rs", source, target, view=view)
        self.assertEqual(result["status"], "mixed")
        result["witnesses"][0]["blocks"].clear()
        start = source.index("paint()")
        spec = dict(events=[dict(start=start, end=start + 7, next=[1, 1])],
                    phase="before", allowed=[1], initial=0)
        legacy = view.assess("Canvas.rs", start, start + 7, fact="guarded_events",
                             contract=spec)["facts"]["guarded_events"]
        self.assertNotIn("comparison", legacy)
        self.assertFalse(legacy["complete"])
        self.assertTrue(query("rs", source, target, view=view)["witnesses"][0]["blocks"])
        rejected = query("rs", source, target[:-1], view=view)
        self.assertEqual(rejected["status"], "unknown")
        self.assertIsNone(rejected["target"])

    def test_unexpected_failures_remain_visible(self):
        from unittest.mock import patch

        source = "def art(ink: bool):\n    paint()\n    if ink: draw()"
        for fault in (ValueError("bad graph"), OverflowError("bad graph")):
            with patch("jstring.event_condition._routes", side_effect=fault):
                with self.assertRaisesRegex(type(fault), "bad graph"):
                    query("py", source, "if ink: draw()")
