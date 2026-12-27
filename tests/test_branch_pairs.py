"""Check how the source adapters keep (and forget) paired UI choices."""
import unittest

from jstring import Evaluator


class BranchPairTests(unittest.TestCase):
    def check(self, path, marked, expected):
        prefix, rest = marked.split("«")
        expr, suffix = rest.split("»")
        start = len(prefix.encode())
        source = prefix + expr + suffix
        for explain in (False, True):
            with self.subTest(path=path, explain=explain):
                ev = Evaluator({path: source}, explain=explain)
                self.assertIsNone(ev.source_error(path))
                result = ev.at(path, start, start + len(expr.encode()), text=expr)
                kind = "unknown" if not expected else "constant" if len(expected) == 1 else "finite"
                self.assertEqual(result.kind, kind, result)
                self.assertCountEqual(result.values, expected)
                if explain:
                    self.assertTrue(result.to_dict()["explanation"]["steps"])

    def test_nested_java_branches_and_repeated_prefix(self):
        self.check("Panel.java", '''class Panel {
            String title(boolean compact, boolean news) {
                String icon, label;
                if (compact) {
                    icon = "A";
                    if (news) label = "消息"; else label = "日历";
                } else {
                    icon = "B"; label = "消息";
                }
                return «new StringBuilder(icon).append(label).toString()»;
            }
        }''', ("A消息", "A日历", "B消息"))

    def test_java_wrapper_cache_respects_new_choice(self):
        # Same argument strings at both calls, but only the second argument
        # belongs to the choice used by the final label.
        self.check("Panel.java", '''class Panel {
            static String badge(String s) { return "[" + s + "]"; }
            String title(boolean x, boolean y) {
                String icon, label;
                if (x) icon = "A"; else icon = "B";
                String before = badge(icon);
                if (y) { icon = "A"; label = "1"; }
                else { icon = "B"; label = "2"; }
                return «badge(icon) + label»;
            }
        }''', ("[A]1", "[B]2"))

    def test_separate_condition_evaluations_are_independent(self):
        self.check("menu.js", '''function title(next) {
            let icon, label;
            if (next()) icon = "A"; else icon = "B";
            if (next()) label = "1"; else label = "2";
            return «icon + label»;
        }''', ("A1", "A2", "B1", "B2"))

    def test_distinct_pairs_can_produce_a_single_title(self):
        self.check("menu.js", '''function title(compact) {
            let prefix, suffix;
            if (compact) { prefix = "Home"; suffix = ""; }
            else { prefix = "Ho"; suffix = "me"; }
            return «prefix + suffix»;
        }''', ("Home",))

    def test_optional_else_and_template(self):
        for ext in ("ts", "tsx", "ets"):
            self.check("Panel." + ext, '''function title(compact: boolean): string {
                let icon: string = "A";
                let label: string = "1";
                if (compact) { icon = "B"; label = "2"; }
                const prefix = icon + "·";
                return «`${prefix}${label}`»;
            }''', ("A·1", "B·2"))

    def test_python_elif_and_f_string(self):
        self.check("menu.py", '''def title(mode):
    if mode == 1:
        icon = "A"
        label = "1"
    elif mode == 2:
        icon = "B"
        label = "2"
    else:
        icon = "C"
        label = "3"
    return «f"{icon} {label}"»
''', ("A 1", "B 2", "C 3"))

    def test_overwrite_forgets_the_old_pair(self):
        self.check("Panel.cpp", '''#include <string>
        std::string title(bool compact) {
            std::string icon, label;
            if (compact) { icon = "A"; label = "1"; }
            else { icon = "B"; label = "2"; }
            label = "3";
            return «icon + label»;
        }''', ("A3", "B3"))

    def test_go_pair_survives_copy_and_append(self):
        self.check("panel.go", '''package menu
func title(compact bool) string {
    var icon string
    var label string
    if compact { icon = "A"; label = "1" } else { icon = "B"; label = "2" }
    copy := icon
    copy += ":"
    return «copy + label»
}''', ("A:1", "B:2"))

    def test_one_unknown_alternative_stays_unknown(self):
        self.check("Panel.ts", '''function title(compact: boolean, runtime: string): string {
            let icon: string, label: string;
            if (compact) { icon = "A"; label = "1"; }
            else { icon = "B"; label = runtime; }
            return «icon + label»;
        }''', ())
