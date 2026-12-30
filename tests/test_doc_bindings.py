"""Exact ownership and parameter evidence on inert drawing functions."""
import json
import unittest

from evaluation.quality import doc_bindings as oracle
from jstring.doc_bindings import describe
from jstring.inspection import Inspector
from jstring.structure import FUNCTIONS


def _target(view, file):
    pending = [view.evaluator.root_of(file)]
    while pending:
        node = pending.pop()
        if node.type in FUNCTIONS:
            return node, view._unit(node, view.evaluator.language_of(file))
        pending.extend(node.named_children)
    raise AssertionError("missing classroom function")


def _ask(ext, source):
    file = "Board." + ext
    view = Inspector({file: source})
    return describe(view._ensure_flow(), file, *_target(view, file))


def _raw(source, location):
    span = location["byteOffset"]
    return source.encode()[span["start"]:span["end"]].decode()


class DocBindingsTest(unittest.TestCase):
    def assertUnknown(self, answer):
        self.assertFalse(answer["complete"])
        self.assertEqual(answer["status"], "unknown")
        self.assertTrue(answer["reasons"])
        self.assertIsNone(answer["empty"])
        self.assertEqual(answer["documentation"], [])
        self.assertEqual(answer["parameters"]["status"], "unknown")

    def test_positions_and_overlapping_tag_categories(self):
        text = ("class Board {\r\n/** 尺寸\r\n * @param 边长 像素\r\n * @param 旧名 第一次\r\n"
                " * @param 旧名 第二次\r\n */\r\nstatic int size(int 颜色, int 边长) { return 边长; }\r\n}")
        report = _ask("java", text)
        self.assertEqual(report["status"], "attached")
        binding = report["parameters"]
        self.assertEqual([_raw(text, site) for site in binding["formals"]], ["颜色", "边长"])
        self.assertEqual([_raw(text, tag["site"]) for tag in binding["tags"]], ["边长", "旧名", "旧名"])
        self.assertEqual([tag["site"]["line"] for tag in binding["tags"]], [3, 4, 5])
        self.assertEqual([tag["index"] for tag in binding["tags"]], [1, None, None])
        self.assertEqual(binding["duplicate"], [2])
        self.assertEqual(binding["unmatched"], [1, 2])
        self.assertEqual(binding["missing"], [0])
        for word in ("边长", "颜色", "旧名", "像素"):
            self.assertNotIn(word, json.dumps(report, ensure_ascii=False))

    def test_declaration_ownership_and_modifiers(self):
        method = "int size(int width) { return width; }"
        earlier = "/** Width */ int a;\n"
        report = _ask("java", "class Grid {\n" + earlier + method + "\n}")
        self.assertEqual(report["status"], "absent")
        self.assertEqual(report["parameters"]["missing"], [])
        attached = _ask("java", "class Grid {\n/** Label */\n\n@Deprecated\n" + method + "\n}")
        self.assertEqual(attached["status"], "attached")
        self.assertUnknown(_ask("java", "class Grid {\n@Deprecated /** Label */ " + method + "\n}"))

    def test_export_is_the_attachment_anchor(self):
        for ext in ("js", "ts", "tsx"):
            fn = "function paint(width) { return width; }"
            text = "/** @param {number} width */\nexport default " + fn + "\n"
            result = _ask(ext, text)
            self.assertEqual(_raw(text, result["declaration"]), fn)
            self.assertEqual(result["parameters"]["tags"][0]["index"], 0)
            separated = _ask(ext, "/** old */\n\nexport " + fn + "\n")
            self.assertEqual(separated["status"], "absent")
            self.assertUnknown(_ask(ext, "/** earlier */\nexport /* note */ " + fn + "\n"))

    def test_python_uses_only_first_expression(self):
        for first, status in (("('label')", "attached"), ("'a' 'b'", "attached"),
                              ("'text',", "absent"), ("'x' + 'y'", "absent"),
                              ("b'caption'", "absent"), ("f'caption'", "absent"),
                              ("a = 0", "absent")):
            with self.subTest(first=first):
                report = _ask("py", f"# heading\ndef size():\n    {first}\n    'later'\n    return 2\n")
                self.assertEqual(report["status"], status)
                self.assertEqual(report["parameters"]["status"], "not-applicable")
        self.assertTrue(_ask("py", "def size():\n    (' ' '')\n    return 2\n")["empty"])
        self.assertUnknown(_ask("py", "def size():\n    '\\x20'\n    return 2\n"))

    def test_go_leading_group_and_line_boundaries(self):
        prefix = "package trace\r\nfunc shade() {} // shade\r\n"
        target = "func Mark(x int) int {return x}\r\n"
        text = prefix + "// Mark 尺寸\r\n// next\r\n" + target
        result = _ask("go", text)
        self.assertEqual([_raw(text, p) for p in result["documentation"]], ["// Mark 尺寸", "// next"])
        self.assertEqual(_ask("go", prefix + target)["status"], "absent")
        self.assertEqual(_ask("go", prefix + "// Mark\n\n" + target)["status"], "absent")
        self.assertUnknown(_ask("go", prefix + "/* One */ /* Two */\n" + target))
        self.assertUnknown(_ask("go", prefix + "// Mark\n//go:noinline\n" + target))

    def test_rust_outer_markers_survive_whitespace(self):
        target = "fn mark(width: i32) -> i32 { width }\n"
        text = "//! Panel\n/// 描线\r\n\n// aside\n//// ruler\n/** end */\n" + target
        report = _ask("rs", text)
        self.assertEqual([_raw(text, p) for p in report["documentation"]], ["/// 描线", "/** end */"])
        self.assertUnknown(_ask("rs", "/// outer\n//! inner\n" + target))
        self.assertUnknown(_ask("rs", '/// outer\n#[doc = "added"]\n' + target))
        self.assertUnknown(_ask("rs", "fn mark() { //! caption\n}\n"))
        self.assertEqual(_ask("rs", "//! file\n/***/\n" + target)["status"], "absent")

    def test_doxygen_tag_and_trailing_markers(self):
        for ext in ("c", "cpp"):
            fn = "int stroke(int x) {return x;}\n"
            text = "int step; ///< Step\n/// @param[in] x size\n/// \\param x second\n" + fn
            result = _ask(ext, text)
            self.assertEqual(len(result["documentation"]), 2)
            self.assertEqual(result["parameters"]["duplicate"], [1])
            self.assertEqual(result["parameters"]["missing"], [])
            self.assertEqual(_ask(ext, "int size; /**< size */\n" + fn)["status"], "absent")
            self.assertUnknown(_ask(ext, "/** @fn stroke */\n" + fn))

    def test_partial_evidence_does_not_claim_missing(self):
        for ext, text in (
            ("js", "/** @param point.x width */\nfunction size(point) {return 1;}\n"),
            ("js", "/** @param point width */\nfunction size({x}) {return x;}\n"),
            ("ts", "/** @param x */\nfunction size(x?: number) {return x;}\n"),
            ("cpp", "/** @param x width */\nint size(int x /**< step */) {return x;}\n"),
            ("c", "/** @param x width */\nint size(int x, ...) {return x;}\n"),
        ):
            with self.subTest(ext=ext, text=text):
                answer = _ask(ext, text)
                self.assertFalse(answer["complete"])
                self.assertEqual(answer["status"], "attached")
                self.assertEqual(len(answer["documentation"]), 1)
                self.assertTrue(answer["parameters"]["reasons"])
                for key in ("tags", "formals", "missing", "unmatched", "duplicate"):
                    self.assertEqual(answer["parameters"][key], [])

    def test_reject_stale_syntax_and_detach_results(self):
        file = "Panel.java"
        text = "class Panel {\n/** @param x */\nint size(int x) { return x; }\n}"
        view = Inspector({file: text})
        node, unit = _target(view, file)
        snapshot = describe(view._ensure_flow(), file, node, unit)
        snapshot["parameters"]["tags"][0]["site"].clear()
        self.assertEqual(describe(view._ensure_flow(), file, node, unit)["parameters"]["tags"][0]["site"]["line"], 2)
        updated = view.updated({file: text.replace("@param x", "@param y")})
        self.assertUnknown(describe(updated._ensure_flow(), file, node, unit))
        new = describe(updated._ensure_flow(), file, *_target(updated, file))
        self.assertEqual(new["parameters"]["unmatched"], [0])
        broken = view.updated({file: "class Panel {"})
        self.assertUnknown(describe(broken._ensure_flow(), file, node, unit))
        self.assertUnknown(describe(view._ensure_flow(), file, node.child_by_field_name("name"), unit))

    def test_limits(self):
        target = "fn mark() {}\n"
        self.assertEqual(len(_ask("rs", "/// row\n" * 32 + target)["documentation"]), 32)
        self.assertUnknown(_ask("rs", "/// row\n" * 33 + target))
        fn = "function mark(x) {return x;}\n"
        self.assertUnknown(_ask("js", "/** " + "p" * 8192 + " */\n" + fn))
        self.assertUnknown(_ask("js", "/**\n" + " * line\n" * 128 + " */\n" + fn))
        for count, status in ((64, "checked"), (65, "unknown")):
            report = _ask("js", "/**\n" + " * @param x width\n" * count + " */\n" + fn)
            self.assertEqual(report["parameters"]["status"], status)

    def test_frozen_protocol(self):
        ledger = oracle.register()
        forward = oracle.replay(ledger, "typed")
        self.assertEqual(forward["counts"], dict(attachedExact=72, absentExact=50, partialExact=24, unknownExact=20))
        self.assertEqual(forward, oracle.replay(ledger, "typed", reverse=True))


if __name__ == "__main__":
    unittest.main()
