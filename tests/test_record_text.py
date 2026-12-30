"""Local palette aliases and value partitions, without executing the source."""
import json
import unittest
from unittest.mock import patch

from jstring import Inspector, Reason, Request


PY = """def draw(left, shade):
    first = {'pigment': 'ochre'}
    second = {'pigment': 'ochre'}
    brush = first if left else second
    if shade:
        brush['pigment'] = 'sienna'
    tone = first['pigment']
    return tone
"""
JS = """function draw(left, shade) {
    const first = {pigment: 'ochre'};
    const second = {pigment: 'ochre'};
    const brush = left ? first : second;
    brush.pigment = shade ? 'sienna' : 'ochre';
    const tone = first['pigment'];
    return stroke(tone);
}
"""


def ask(src, ext="py"):
    file = "Drawing." + ext
    data = src.encode()
    start = data.rindex(b"tone")
    query = Request(file, start, start + 4, "argument_sources",
                    {"boundary": "function", "choices": "composed-text"})
    return Inspector({file: data}).decide(query)


class RecordText(unittest.TestCase):
    def check(self, src, groups, ext="py", excluded=()):
        d = ask(src, ext)
        self.assertEqual(d.reason, Reason.SOLVED, d.diagnostics)
        fact = d.answer["facts"]["argument_sources"]
        self.assertEqual(fact["scope"], "composed-text")
        self.assertEqual(fact["groups"], groups)
        self.assertEqual(fact["excluded"], list(excluded))
        self.assertTrue(fact["evidence"] and fact["complete"])
        self.assertLessEqual(fact["steps"], 32768)
        for private in ("pigment", "ochre", "sienna", "brush"):
            self.assertNotIn(private, json.dumps(fact))

    def test_conditional_alias_updates_only_selected_rows(self):
        self.check(PY, [[0, 1, 2], [3]])
        for ext in ("js", "ts", "tsx", "ets"):
            with self.subTest(ext=ext):
                src = JS if ext == "js" else JS.replace("(left, shade)", "(left: boolean, shade: boolean)")
                self.check(src, [[0, 1, 2], [3]], ext)

    def test_branch_replacement_does_not_retarget_alias(self):
        src = """def draw(shade, done):
    if done:
        return 'blank'
    palette = {'pigment': 'ochre'}
    brush = palette
    if shade:
        palette = {'pigment': 'ochre'}
    brush['pigment'] = 'sienna'
    tone = palette['pigment']
    return tone
"""
        self.check(src, [[0], [1]], excluded=[2, 3])
        self.check(src.replace("tone = palette", "tone = brush"), [[0, 1]], excluded=[2, 3])

    def test_alias_choice_at_join_and_snapshot_before_write(self):
        src = PY.replace("brush = first if left else second",
                         "if left:\n        brush = first\n    else:\n        brush = second")
        self.check(src, [[0, 1, 2], [3]])
        src = src.replace("    if shade:", "    saved = first['pigment']\n    if shade:")
        self.check(src.replace("tone = first['pigment']", "tone = saved"), [[0, 1, 2, 3]])

    def refused(self, src, ext="py", reason=Reason.UNSUPPORTED):
        d = ask(src, ext)
        self.assertEqual(d.reason, reason, d.diagnostics)
        fact = d.answer["facts"]["argument_sources"]
        self.assertFalse(fact["complete"] or fact["groups"] or fact["evidence"])
        self.assertEqual(fact["comparison"], "unknown")

    def test_unknown_shapes_and_effects(self):
        for old, new in [
            ("brush['pigment']", "brush[left]"),
            ("first['pigment']", "first['paper']"),
            ("first['pigment']", "first['pigment',]"),
            ("{'pigment': 'ochre'}", "{'pigment': 'ochre', 'pigment': 'sienna'}"),
            ("else second", "else palette"),
            ("if shade:", "stroke(brush)\n    if shade:"),
        ]:
            with self.subTest(new=new):
                self.refused(PY.replace(old, new))
        for new in ("get pigment() { return 'ochre'; }", "pigment: 'ochre', 'pigment': 'sienna'",
                    "pigment: 'ochre', __proto__: 'paper'", "[left]: 'ochre'"):
            with self.subTest(new=new):
                self.refused(JS.replace("pigment: 'ochre'", new), "js")
        self.refused(JS.replace("const first = {pigment: 'ochre'};", "let first;"), "js")

    def test_exhaustion_discards_partial_results(self):
        with patch("jstring.guards._MAX_STEPS", 6):
            self.refused(PY, reason=Reason.EXHAUSTED)
