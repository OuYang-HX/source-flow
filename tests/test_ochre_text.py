import hashlib
import json
from collections import Counter
from pathlib import Path
import unittest
from evaluation.quality.ochre_text import frozen, registration

REG = Path(__file__).resolve().parents[1]/'evaluation'/'quality'/'results'/'ochre_text'/'registration.json'


def canonical(x):
    return (json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(',', ':'))+'\n').encode()


class WorksheetTests(unittest.TestCase):
    def test_registration(self):
        rows = frozen()
        self.assertEqual(rows, frozen())
        self.assertEqual(REG.read_bytes(), canonical(registration()))
        reg = json.loads(REG.read_bytes())
        self.assertEqual(reg['count'], 168)
        for key, keys in [('inputs_sha256', set(rows[0])-{'expected','origins'}),
                          ('labels_sha256', {'id','expected','origins'})]:
            data = [{k:r[k] for k in keys} for r in rows]
            self.assertEqual(reg[key], hashlib.sha256(canonical(data)).hexdigest())

    def test_distribution(self):
        rows = frozen()
        self.assertEqual(len(rows), 168)
        self.assertEqual(len(set(r['id'] for r in rows)), 168)
        self.assertEqual(len(set(r['source'] for r in rows)), 168)
        counts = Counter((r['language'],r['group'],r['split'],r['expected']) for r in rows)
        for lang in 'java javascript typescript tsx arkts python'.split():
            for split, n in [('calibration',8), ('holdout',4)]:
                for label in ['literal-only','parameter-component']:
                    self.assertEqual(counts[lang,'regular',split,label], n)
                self.assertEqual(counts[lang,'protection',split,'unknown'], 2)

    def test_positions(self):
        for r in frozen():
            source = r['source'].encode()
            a,b = r['start'],r['end']
            token = source[a:b]
            self.assertRegex(token, rb'^[a-z]+$')
            self.assertRegex(source[:a], rb'name(: string)? = $')
            self.assertRegex(source[:a], rb'\b'+token+rb'(: string)? = ')
            self.assertIn(source[b:b+1], (b';',b'\n'))
            origins = list(map(tuple,r['origins']))
            self.assertEqual(origins, sorted(set(origins)))
            self.assertEqual(not origins, r['expected']=='unknown')
            self.assertEqual(any(k=='parameter' for _,_,k in origins),
                             r['expected']=='parameter-component')
            for i,j,k in origins:
                self.assertTrue(0 <= i < j < a)
                if k == 'literal':
                    self.assertRegex(source[i:j],rb'^"[A-Za-z]+"$')
                else:
                    self.assertEqual(k,'parameter')
                    self.assertIn(source[i:j], (b'paper',b'pigment'))
                    self.assertLessEqual(j,source.index(b')'))
