"""Count drawing inputs with no matching shade or a cross-arm transfer."""

from unittest import TestCase

from jstring.review import review
from jstring.review_queue import select
from tests.test_review_contract import record


HEADS = {
    "java": "class Sheet { static void paint(int x) { int shade = x + 1;",
    "go": "package art\nfunc paint(x int) {\n    shade := x + 1",
    "c": "void paint(int x) { int shade = x + 1;",
    "cpp": "void paint(int x) { int shade = x + 1;",
    "js": "function paint(x) { let shade = x + 1;",
    **{ext: "function paint(x: number): void { let shade: number = x + 1;"
       for ext in ("ts", "tsx", "ets")},
}


class SwitchDispatchLanguages(TestCase):
    def check(self, ext, arms, unhandled, crosses):
        path = "Sheet." + ext
        selector = "shade" if ext == "go" else "(shade)"
        site = f"switch {selector} {{\n{arms}\n}}"
        src = HEADS[ext] + "\n    " + site + "\n" + ("} }" if ext == "java" else "}") + "\n"
        for prop, count in (("unhandled", unhandled), ("crosses", crosses)):
            with self.subTest(ext=ext, arms=arms, prop=prop):
                options = dict(property=prop, domains=[[0, 3]])
                report = review(None, {path: src.encode()}, [record(path, src, site)],
                                whole_match=True, facts="switch_dispatch", contract=options)
                fact = report["items"][0]["after"]["facts"]["switch_dispatch"]
                expected = "unknown" if count is None else "present" if count else "absent"
                self.assertEqual(fact["comparison"], expected)
                if count is not None:
                    self.assertEqual((fact["unhandled"], fact["crosses"]), (unhandled, crosses))
                self.assertEqual(bool(select(report, "switch-dispatch")[0]), expected != "absent")

    def test_only_two_shades_match_and_go_ends_implicitly(self):
        for ext in HEADS:
            arms = "case 1: shade = 7;\ncase 3: return;"
            if ext == "go":
                arms = "case 1: shade = 7\ncase 3: return"
            self.check(ext, arms, 2, 0 if ext == "go" else 1)

    def test_default_and_explicit_exits(self):
        for ext in HEADS:
            arms = "case 2: shade = 8; break;\ndefault: return;"
            if ext == "go":
                arms = "case 2: shade = 8\n    break\ndefault: return"
            self.check(ext, arms, 0, 0)

    def test_empty_labels_and_conditional_break(self):
        # Shades 1 and 2 share an arm. Only shade 2 passes through label 3.
        for ext in HEADS:
            if ext == "go":
                continue
            self.check(ext, "case 1:\ncase 2: if (x < 1) { break; } shade = 6;\n"
                       "case 3:\ncase 4: return;", 0, 1)

    def test_explicit_go_transfer_and_java_arrow_arms(self):
        self.check("go", "case 1: shade = 8\n    fallthrough\ndefault: return", 0, 1)
        self.check("java", "case 1 -> { shade = 8; }\ndefault -> { return; }", 0, 0)

    def test_unresolved_drawing_operation_stays_queued(self):
        self.check("js", "case 1: shade = tint(x);\ncase 2: return;", None, None)
