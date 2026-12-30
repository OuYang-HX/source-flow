import copy
import unittest
from evaluation.quality.sql_range_exercises import check, exercises, score


class ScoreTests(unittest.TestCase):
    def setUp(self):
        self.cases = list(exercises())

    def test_fake_success(self):
        pairs = []
        for case in self.cases:
            a = copy.deepcopy(case['oracle'])
            fact = a['facts']['storage_values']
            if not fact['complete']:
                fact.update(reasons=['unsupported'], evidence=[])
            else:
                fact['evidence'].reverse()
                for item in fact['evidence']:
                    b = item['byteOffset']
                    text = case['source'].encode()[b['start']:b['end']].decode()
                    if item['role'] == 'sql-column':
                        self.assertEqual(text.lower(), fact['column'])
            pairs.append([a, a])
        result = score(self.cases, pairs)
        self.assertTrue(all(not r['errors'] for r in result['rows']))

    def test_corruption(self):
        case = self.cases[0]
        for key, value in [('ordinal', True), ('complete', 1), ('storageClass', 'TEXT'),
                           ('comparison', 'outside'), ('column', 'wrong'), ('inputClass', 'INTEGER')]:
            a = copy.deepcopy(case['oracle'])
            a['facts']['storage_values'][key] = value
            self.assertIn(key, check(case, a))
        for i in range(3):
            a = copy.deepcopy(case['oracle'])
            item = a['facts']['storage_values']['evidence'][i]
            item['byteOffset']['end'] += 1
            self.assertIn(item['role'], check(case, a))
        a = copy.deepcopy(case['oracle'])
        a['line'] = float(a['line'])
        self.assertIn('line', check(case, a))
        self.assertEqual(score([case], [[case['oracle'], a]])['stable'], 0)

    def test_guard_claim(self):
        case = self.cases[-1]
        a = copy.deepcopy(case['oracle'])
        a['facts']['storage_values'].update(storageClass='INTEGER', reasons=['unsupported'])
        self.assertIn('storageClass', check(case, a))

    def test_utf8(self):
        case = next(c for c in self.cases if '墨' in c['source'] and c['oracle']['facts']['storage_values']['ordinal'] == 2)
        a = copy.deepcopy(case['oracle'])
        a['byteOffset']['start'] = case['source'].index("'008'")
        self.assertIn('byteOffset', check(case, a))
