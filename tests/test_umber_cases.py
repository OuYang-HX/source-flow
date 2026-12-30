import hashlib
import importlib.util
import json
import unittest
from collections import Counter
from pathlib import Path

REG = Path(__file__).resolve().parents[1]/'evaluation'/'quality'/'results'/'umber_cases'/'registration.json'
spec = importlib.util.spec_from_file_location('umber_cases', REG.parents[2]/'umber_cases.py')
cases = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cases)


class TestUmber(unittest.TestCase):
    def setUp(self):
        self.rows = cases.frozen()

    def test_repeat(self):
        self.assertEqual(self.rows, cases.frozen())
        self.assertEqual(len(self.rows), 120)

    def test_identity(self):
        for key in ('id', 'source', 'file'):
            self.assertEqual(len({r[key] for r in self.rows}), 120)
        for r in self.rows:
            self.assertEqual(set(r), set('id file language source start end group family split expected'.split()))
            self.assertTrue(r['id'].isascii())
            self.assertEqual(r['file'], r['id']+'.java')
            self.assertEqual(r['language'], 'java')
            self.assertNotIn('\r', r['source'])
            self.assertTrue(r['source'].endswith('\n'))

    def test_counts(self):
        for family in ('expression', 'guard', 'assertion'):
            for split in ('calibration', 'holdout'):
                found = Counter((r['group'], r['expected']) for r in self.rows
                                if (r['family'], r['split']) == (family, split))
                self.assertEqual(found, {('regular','always-true'):8,
                                         ('regular','always-false'):8,
                                         ('protection','unknown'):4})

    def test_offsets(self):
        for r in self.rows:
            left, right = {'expression': ('return ', ';'),
                           'guard': ('if (', ') {'),
                           'assertion': ('assert ', ' : "')}[r['family']]
            line = r['source'].splitlines()[6].strip()
            self.assertTrue(line.startswith(left))
            target = line[len(left):].split(right)[0]
            self.assertTrue(target.strip())
            self.assertEqual(r['source'].encode()[r['start']:r['end']].decode(), target)

    def test_registration(self):
        reg = json.loads(REG.read_text(encoding='utf8'))
        self.assertEqual(reg, cases.registration())
        self.assertEqual(reg['count'], len(self.rows))
        for key, labels in [('inputs_sha256', False), ('labels_sha256', True)]:
            data = [{k:v for k,v in r.items() if
                     (k in ('id','expected') if labels else k != 'expected')} for r in self.rows]
            raw = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',',':'))+'\n'
            self.assertEqual(hashlib.sha256(raw.encode()).hexdigest(), reg[key])


if __name__ == '__main__':
    unittest.main()
