import json
from collections import Counter
from pathlib import Path
import unittest

from evaluation.quality.gouache_cases import frozen, registration


class GouacheTests(unittest.TestCase):
    def test_registration(self):
        path = Path(__file__).resolve().parents[1] / 'evaluation/quality/results/gouache_cases/registration.json'
        self.assertEqual(json.loads(path.read_bytes()), registration())
        cases = frozen()
        self.assertEqual(len(cases), 280)
        self.assertEqual(len({c['id'] for c in cases}), 280)
        self.assertEqual(len({c['file'] for c in cases}), 280)
        self.assertEqual(cases, frozen())
        langs = 'javascript typescript tsx arkts java python go rust c cpp'.split()
        for lang in langs:
            self.assertEqual(Counter(c['group'] for c in cases if c['language'] == lang),
                             {'regular': 24, 'protection': 4})

    def test_spans_and_tables(self):
        for c in frozen():
            data = c['source'].encode()
            target = data[c['start']:c['end']].decode()
            self.assertTrue(target.startswith('if '))
            self.assertTrue(target.endswith('paint()' if c['language'] == 'python' else '}'))
            self.assertEqual(data[c['end']:c['end']+1], b'\n')
            spec = c['contract']
            self.assertEqual(spec['phase'], 'before')
            self.assertEqual(spec.get('booleanInputs'), True if c['language'] == 'javascript' else None)
            events = spec['events']
            self.assertTrue(1 <= len(events) <= 8)
            states = range(len(events[0]['next']))
            self.assertTrue(2 <= len(states) <= 4)
            self.assertIn(spec['initial'], states)
            self.assertTrue(set(spec['allowed']) <= set(states))
            last = 0
            for event in events:
                self.assertTrue(last <= event['start'] < event['end'] <= c['start'])
                last = event['end']
                self.assertRegex(data[event['start']:last].decode(), r'^[a-z]+\(\)$')
                self.assertEqual(len(event['next']), len(states))
                self.assertTrue(set(event['next']) <= set(states))
            if c['group'] == 'protection':
                self.assertIsNone(c['rows'])
                continue
            self.assertEqual(len(c['rows']), 4)
            for row in c['rows']:
                if row is not None:
                    self.assertIn(row['state'], states)
                    self.assertIs(type(row['condition']), bool)

    def test_hand_recorded_paths(self):
        # Independent event activation masks; bit i denotes input row i.
        paths = [(12,), (10,), (12,), (12,10), (12,10), (3,5), (12,10),
                 (12,10), (15,12,5), (12,3,5), (12,10), (12,10), (12,10),
                 (12,10), (12,3,10), (15,3,10), (12,10), (12,10), (12,3,10),
                 (15,12,10), (2,), (8,), (12,5), (15,)]
        choices = [12,5,10,14,4,14,6,7,9,2,8,14,4,1,13,4,8,14,11,6,2,7,3,13]
        for c, masks, choice in zip(frozen()[:24], paths, choices, strict=True):
            spec = c['contract']
            for i, row in enumerate(c['rows']):
                state = spec['initial']
                for event, mask in zip(spec['events'], masks, strict=True):
                    if mask & (1 << i):
                        state = event['next'][state]
                if row is not None:
                    self.assertEqual(row, dict(state=state, condition=bool(choice & (1 << i))))


if __name__ == '__main__':
    unittest.main()
