import importlib.util
import json
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('bv',Path(__file__).resolve().parents[1]/
                                             'evaluation/quality/boolean_variants.py')
bv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bv)


class TestPalette(unittest.TestCase):
    def test_oracle(self):
        rows = json.loads((bv.OUT/'cases.json').read_text())
        self.assertEqual(len(rows),130)
        self.assertEqual(len(set(c['id'] for c in rows)),len(rows))
        for c, stored in zip(bv.cases(), rows, strict=True):
            self.assertNotEqual(stored.pop('syntax_ok'),c['broken'])
            self.assertEqual(c, stored)
            if c['expected']:
                result = dict(c['expected'], evidence=[c['file'],c['start'],c['end']])
                self.assertTrue(bv.score(c,result))
                self.assertFalse(bv.score(c,dict(result,essential=[-1])))
                self.assertFalse(bv.score(c,c['expected']))
            else:
                self.assertFalse(bv.score(c,{}))
        sample = next(c for c in rows if c['id']=='sql-3-flat-1-true-nullable')
        self.assertEqual(sample['expected']['counts'],dict(true=11,false=0,null=1))

    def test_saved(self):
        if not (bv.OUT/'forward.json').exists():
            self.skipTest('before capture')
        for order in ('forward','reverse'):
            rows = json.loads((bv.OUT/(order+'.json')).read_text())
            cases = json.loads((bv.OUT/'cases.json').read_text())
            if order=='reverse':
                cases.reverse()
            for c,r in zip(cases,rows,strict=True):
                self.assertEqual(c['id'],r['id'])
                self.assertEqual(bv.score(c,r['normalized']),r['pass'])
                self.assertIn('raw',r)


if __name__ == '__main__':
    unittest.main()
