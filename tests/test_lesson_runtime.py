"""Exercise exact spans on tiny palettes with no archive or external command."""
from copy import deepcopy
from hashlib import sha256
import unittest

from evaluation.quality.lesson_runtime import _at, _projection


class LessonRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.raw = ("// 蓝\nclass Sketch { void draw(){ if (false) { int shade=3; } "
                    "int size=4; } }").encode()
        self.row = dict(number=1, sha256=sha256(self.raw).hexdigest(), hits=[])
        for part in (b"int shade=3;", b"int size=4;"):
            start = self.raw.index(part)
            self.row["hits"].append(dict(start_byte=start, end_byte=start+len(part), method_index=0))

    def test_reverse_and_batch(self):
        normal = _at(self.row, self.raw)
        self.assertEqual(normal, _at(self.row, self.raw, reverse=True))
        actions = [_projection(self.row, v, site) for v, site in zip(normal, self.row["hits"])]
        self.assertEqual(actions, ["exclude", "retain"])
        with self.assertRaises(ValueError):
            _at(self.row, self.raw + b" ")

    def test_absent_evidence_or_declaration(self):
        hit = self.row["hits"][0]
        original = _at(self.row, self.raw)[0]
        for changes in [dict(evidence=[]), dict(selectedBlocks=[]), dict(reachedBlocks=[8]),
                        dict(scope="statement"), dict(mayReach=None), dict(excludedBlocks=[])]:
            reply = deepcopy(original)
            reply["answer"]["facts"]["reachability"].update(changes)
            self.assertEqual(_projection(self.row, reply, hit), "unknown")
        self.assertEqual(_projection(self.row, original, dict(hit, method_index=None)), "unknown")
        with self.assertRaisesRegex(ValueError, "unsubstantiated"):
            _projection(self.row, original, self.row["hits"][1])

    def test_invalid_byte_no_answer(self):
        self.row["hits"][0]["start_byte"] += 1
        decision = _at(self.row, self.raw)[0]
        self.assertEqual(decision["reason"], "invalid_input")
        self.assertEqual(_projection(self.row, decision, self.row["hits"][0]), "unknown")
        with self.assertRaisesRegex(ValueError, "unreported"):
            _projection(self.row, dict(decision, diagnostics=[]), self.row["hits"][0])

    def test_no_rule_and_no_hit(self):
        for value in (None, []):
            self.row["hits"] = value
            self.assertIs(_at(self.row, self.raw), value)
