import json
from pathlib import Path
import unittest

from evaluation.quality import swatch_cases as sw


class SwatchTests(unittest.TestCase):
    def test_registration(self):
        path = Path(sw.__file__).parent / 'results/swatch_cases/registration.json'
        self.assertEqual(json.loads(path.read_text()), sw.registration())
        self.assertEqual(sw.registration()['counts'], {'regular': 72, 'protection': 12})
        self.assertEqual(sw.frozen(), sw.frozen())

    def test_anchors(self):
        paths = set()
        for case in sw.frozen():
            self.assertEqual(len(case['providers']), 1)
            self.assertLessEqual(len(case['parents']), 2)
            source = case['source']
            self.assertEqual(source.count('assert '), 1)
            assertion = source[source.index('assert '):].split(';')[0] + ';'
            self.assertEqual(source.encode()[case['start']:case['end']], assertion.encode())
            for unit in [case] + case['providers'] + case['parents']:
                self.assertNotIn(unit['file'], paths)
                paths.add(unit['file'])
                if unit is case:
                    continue
                name = Path(unit['file']).stem
                self.assertEqual(unit['source'].encode()[unit['start']:unit['end']], name.encode())
                self.assertIn('public class ' + name, unit['source'])
            for child, parent in zip([case] + case['parents'], case['parents']):
                self.assertIn(' extends ' + Path(parent['file']).stem, child['source'])

    def test_outcomes(self):
        counts = set()
        for case in sw.frozen():
            truth = case['truth']
            if case['group'] == 'protection':
                self.assertIsNone(truth)
                continue
            n = 2 ** case['source'].count('boolean ')
            counts.add(n)
            self.assertEqual(truth['disabled'], [['skipped', 1, False]] * n)
            rows = truth['enabled']
            self.assertEqual(len(rows), n)
            for row in rows:
                self.assertIn(row, [['passed', 1, False], ['stopped', 1, True]])
            if n > 1:
                self.assertEqual({row[0] for row in rows}, {'passed', 'stopped'})
            if case['family'] in ('pair', 'reverse'):
                order = [0, 1, 2, 3] if case['family'] == 'pair' else [0, 2, 1, 3]
                expected = (int(case['id'].split('-')[1]) - 1) % 4
                self.assertEqual([row[2] for row in rows], [x != expected for x in order])
        self.assertEqual(counts, {1, 2, 4})
