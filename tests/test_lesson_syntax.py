"""In-memory drawing example. No archive, scanner or fixture loading."""
from copy import deepcopy
import json
import unittest

from evaluation.quality import lesson_syntax as lesson


def _hit(rule, raw, text):
    start = raw.index(text.encode())
    return dict(file=".\\Drawing.java", language="Java", severity="info", ruleId=rule, text=text,
                range=dict(byteOffset=dict(start=start, end=start + len(text.encode()))))


class LessonSyntaxTests(unittest.TestCase):
    def setUp(self):
        raw = "// 色彩\r\nclass Drawing { void paint(){ dot(); } void dot(){} }".encode()
        methods = []
        self.bounds = []
        for label, method in [(True, "void paint(){ dot(); }"), (None, "void dot(){}")]:
            hit = _hit("classroom-java-declaration", raw, method)
            self.bounds.insert(0, hit)
            span = hit["range"]["byteOffset"]
            methods.append(dict(label=label, start_byte=span["start"], end_byte=span["end"]))
        self.batch = {"Drawing.java": (8, 193, methods, raw)}
        self.codes = {"draw": 193, "other": 252}
        self.rows = [_hit("edu-transport", lesson._marked(raw), "sfSyntaxTransport"),
                     _hit("draw", raw, "void dot(){}"), _hit("draw", raw, "Drawing"),
                     _hit("other", raw, "dot"), _hit("draw", raw, "dot();")]

    def test_all_positions_including_unlabeled_outside_and_repeated(self):
        self.rows.append(self.rows[-1])
        result = lesson._collect(self.batch, self.codes, self.rows, self.bounds)
        records, cross, markers = result
        self.assertEqual([h["method_index"] for h in records[0]["hits"]], [None, 0, 0, 1])
        self.assertEqual(cross, {"other": 1})
        self.assertEqual(markers, 1)
        self.assertNotIn("Drawing", json.dumps(records))
        self.assertEqual(result, lesson._collect(self.batch, self.codes, self.rows[::-1], self.bounds[::-1]))

    def test_no_direct_rule_is_distinct_from_empty(self):
        for code, expected in [(253, None), (193, [])]:
            number, _, methods, raw = self.batch["Drawing.java"]
            batch = {"Drawing.java": (number, code, methods, raw)}
            rows, cross, _ = lesson._collect(batch, self.codes, [self.rows[0], self.rows[3]], self.bounds)
            self.assertEqual(rows[0]["hits"], expected)
            self.assertEqual(cross, {"other": 1})

    def test_transport_and_coverage(self):
        for rows, bounds in [(self.rows[1:], self.bounds), (self.rows + self.rows[:1], self.bounds),
                             (self.rows, self.bounds[1:]), (self.rows, self.bounds * 2)]:
            with self.assertRaises(ValueError):
                lesson._collect(self.batch, self.codes, rows, bounds)

    def test_reject_inconsistent_results_even_for_cross_group(self):
        for field, value in [("text", "arc"), ("file", "Else.java"), ("language", "Other"),
                             ("ruleId", "extra"), ("severity", "error")]:
            rows = deepcopy(self.rows)
            rows[3][field] = value
            with self.assertRaises(ValueError):
                lesson._collect(self.batch, self.codes, rows, self.bounds)
        for hit in [self.rows[-1], self.bounds[0]]:
            span = hit["range"]["byteOffset"]
            span["start"] -= 1
            with self.assertRaises(ValueError):
                lesson._collect(self.batch, self.codes, self.rows, self.bounds)
            span["start"] += 1

    def test_marker_is_outside_original_bytes(self):
        self.rows.append(dict(self.rows[0], ruleId="draw"))
        with self.assertRaises(ValueError):
            lesson._collect(self.batch, self.codes, self.rows, self.bounds)
