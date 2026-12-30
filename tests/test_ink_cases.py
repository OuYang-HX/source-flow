import json
import runpy
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'evaluation/quality'
INK = runpy.run_path(str(ROOT / 'ink_cases.py'))


class InkTest(unittest.TestCase):
    def test_math(self):
        wrap, div = INK['signed'], INK['quotient']
        self.assertEqual(wrap(2147483648), -2147483648)
        self.assertEqual(wrap(-2147483649), 2147483647)
        self.assertEqual(div(-19, 5), -3)
        self.assertEqual(div(19, -5), -3)
        self.assertEqual(wrap(div(-2147483648, -1)), -2147483648)
        ops = {name: fn for name, _, fn in INK['OPS']}
        self.assertEqual(ops['remainder'](-19, 5), -4)
        self.assertEqual(ops['unsigned'](-1, 33), 2147483647)
        self.assertEqual(ops['right'](-5, -31), -3)
        self.assertEqual(wrap(ops['left'](1, -1)), -2147483648)

    def test_cases(self):
        cases = INK['frozen']()
        self.assertEqual(cases, INK['frozen']())
        self.assertEqual(len(cases), 198)
        for key in ('id', 'file', 'source'):
            self.assertEqual(len(set(c[key] for c in cases)), len(cases))
        seen = set()
        later = False
        for c in cases:
            self.assertEqual(set(c), set('id language file source start end family group truth'.split()))
            target = c['source'].encode()[c['start']:c['end']].decode()
            self.assertRegex(target, r'^assert [^;]+;$')
            self.assertEqual(c['source'].count(target), 1)
            if c['group'] == 'protection':
                self.assertIsNone(c['truth'])
                continue
            n = 1 << c['source'].count('boolean ')
            enabled, disabled = (c['truth'][k] for k in ('enabled', 'disabled'))
            self.assertEqual((len(enabled), len(disabled)), (n, n))
            for (first, count, fail), (skip, total, bad) in zip(enabled, disabled):
                seen.update((first, skip))
                self.assertFalse(bad)
                self.assertTrue(0 <= count <= total <= 5)
                self.assertEqual(skip == 'skipped', total > 0)
                self.assertEqual(first in ('passed', 'stopped'), count > 0)
                if fail:
                    self.assertEqual(first, 'stopped' if count == 1 else 'passed')
                    later |= count > 1
        self.assertTrue(later)
        self.assertEqual(seen, set('passed stopped returned bypassed earlierStop skipped'.split()))

    def test_registration(self):
        path = ROOT / 'results/ink_cases/registration.json'
        self.assertEqual(json.loads(path.read_text()), INK['registration']())


if __name__ == '__main__':
    unittest.main()
