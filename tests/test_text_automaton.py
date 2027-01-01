"""Finite drawing alphabets and independent short-string checks."""

from itertools import product
import unittest

from jstring.text_automaton import copy_spec, predicate, valid


def _palette():
    # State 1 remembers a trailing brush. State 2 remembers a brush followed by ink.
    return dict(model="dfa", alphabet="🖌墨", initial=0,
                transitions=[[1, 0, 0], [1, 2, 0], [2, 2, 2]], accepting="001")


class TextAutomatonTest(unittest.TestCase):
    def test_enumeration_and_complement(self):
        spec = _palette()
        match = predicate(spec)
        opposite = predicate(dict(spec, accepting="110"))
        for length in range(6):
            for sequence in product("🖌墨纸🎨", repeat=length):
                text = "".join(sequence)
                expected = "🖌墨" in text
                self.assertIs(match(text), expected)
                self.assertIs(opposite(text), not expected)

    def test_empty_and_default_column(self):
        spec = dict(model="dfa", alphabet="画", initial=1,
                    transitions=[[0, 0], [1, 0]], accepting="01")
        match = predicate(spec)
        self.assertIs(match(""), True)
        self.assertIs(match("画画"), True)
        self.assertIs(match("画布"), False)
        self.assertIs(match("🖼画"), False)
        self.assertIs(match("画"), True)
        self.assertIs(predicate(_palette())(""), False)

    def test_scalar_spelling(self):
        match = predicate(dict(model="dfa", alphabet="é", initial=0,
                               transitions=[[1, 0], [1, 0]], accepting="01"))
        self.assertTrue(match("café"))
        self.assertFalse(match("cafe\u0301"))
        self.assertFalse(predicate(_palette())("🖌\ufe0f墨"))

    def test_freeze_and_copy(self):
        original = _palette()
        copied = copy_spec(original)
        match = predicate(original)
        self.assertEqual(copied, original)
        self.assertIsNot(original, copied)
        self.assertIsNot(original["transitions"], copied["transitions"])
        for before, after in zip(original["transitions"], copied["transitions"]):
            self.assertIsNot(before, after)
        original["transitions"][0][0] = 0
        original.update(initial=2, alphabet="墨🖌", accepting="000")
        self.assertEqual(copied, _palette())
        copied["transitions"][1].clear()
        self.assertEqual(original["transitions"][1], [1, 2, 0])
        self.assertTrue(match("🖌墨"))
        self.assertFalse(match(""))
        self.assertFalse(match("墨🖌"))

    def test_bounds(self):
        minimum = dict(model="dfa", alphabet="墨", initial=0, transitions=[[0, 0]], accepting="1")
        self.assertIs(valid(minimum), True)
        self.assertTrue(predicate(minimum)("纸墨"))
        alphabet = "赤橙黄绿青蓝紫黑白灰金银粉棕靛🖌"
        maximum = dict(model="dfa", alphabet=alphabet, initial=15,
                       transitions=[list(range(16)) + [0] for _ in range(16)],
                       accepting="0" * 15 + "1")
        self.assertIs(valid(maximum), True)
        match = predicate(maximum)
        self.assertTrue(match(""))
        self.assertTrue(match("墨🖌"))
        self.assertFalse(match("🖌墨"))
        self.assertFalse(valid(dict(maximum, alphabet=alphabet + "墨",
                                    transitions=[[0] * 18 for _ in range(16)])))
        self.assertFalse(valid(dict(minimum, transitions=[[0, 0]] * 17, accepting="1" * 17)))

    def test_invalid_specs(self):
        good = _palette()
        bad = [None, [], (), {}, dict(good, brush=1)]
        bad.extend({k: v for k, v in good.items() if k != key} for key in good)
        for key, values in {
            "model": ("paint", None, 1),
            "alphabet": ("", "墨墨", "墨\ud800", "\udfff纸", ["墨", "纸"]),
            "initial": (False, True, -1, 3, 1.0, "1"),
            "accepting": ("", "01", "0011", "00２", "012", [0, 0, 1]),
            "transitions": (None, [], tuple(good["transitions"]), [(1, 0, 0)] * 3,
                            [[1, 0]] * 3, [[0] * 4] * 3, [None] * 3),
        }.items():
            bad.extend(dict(good, **{key: value}) for value in values)
        for target in (False, True, -1, 3, 0.0, "0", None):
            spec = _palette()
            spec["transitions"][-1][-1] = target
            bad.append(spec)
        for spec in bad:
            with self.subTest(spec=spec):
                self.assertIs(valid(spec), False)
                for build in (copy_spec, predicate):
                    with self.assertRaises(ValueError):
                        build(spec)
