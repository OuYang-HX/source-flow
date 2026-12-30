from collections import Counter
import hashlib
import json
from pathlib import Path
import unittest

from evaluation.quality.ochre_cases import frozen, registration

REG = Path(__file__).resolve().parents[1]/'evaluation'/'quality'/'results'/'ochre_cases'/'registration.json'


def encoded(data):
    return (json.dumps(data, ensure_ascii=False, sort_keys=True,
                       separators=(',', ':')) + '\n').encode()


class OchreTests(unittest.TestCase):
    def test_distribution(self):
        counts = Counter((r['language'], r['group'], r['split'], r['expected'])
                         for r in frozen())
        target = {}
        for lang in 'java javascript typescript tsx arkts python go c cpp rust'.split():
            for split, num in [('calibration', 8), ('holdout', 4)]:
                for answer in ['literal-only', 'parameter-component']:
                    target[lang, 'regular', split, answer] = num
                target[lang, 'protection', split, 'unknown'] = 2
        self.assertEqual(counts, target)

    def test_positions(self):
        for r in frozen():
            self.assertEqual(set(r), set('id language file source start end group split expected origins'.split()))
            src = r['source'].encode()
            self.assertNotIn(b'\r', src)
            i, j = r['start'], r['end']
            token = src[i:j]
            self.assertRegex(token, rb'^[a-z]+$')
            self.assertTrue(src[:i].endswith(b'= '))
            self.assertTrue(src[j:].startswith((b';\n', b'\n')))
            self.assertRegex(src[:i], rb'\b' + token + rb' +:?= ')
            origins = r['origins']
            self.assertEqual(origins, list(map(list, sorted(set(map(tuple, origins))))))
            self.assertEqual(bool(origins), r['group'] == 'regular')
            for lo, hi, kind in origins:
                self.assertTrue(0 <= lo < hi < i)
                self.assertRegex(src[lo:hi], {'literal': rb'^[0-9]+$', 'parameter': rb'^[a-z]+$'}[kind])
                if kind == 'parameter':
                    self.assertTrue(src.index(b'(') < lo < src.index(b')'))
                self.assertFalse(src[lo-1:lo].isalnum() or src[hi:hi+1].isalnum())
            if origins:
                self.assertEqual(any(o[2] == 'parameter' for o in origins),
                                 r['expected'] == 'parameter-component')

    def test_unique(self):
        rows = frozen()
        self.assertTrue(all(r['id'].isascii() for r in rows))
        for field in ['id', 'source']:
            self.assertEqual(len({r[field] for r in rows}), 280)

    def test_stable(self):
        self.assertEqual(frozen(), frozen())
        self.assertEqual(registration(), registration())

    def test_registration(self):
        rows = frozen()
        inputs = [dict(r) for r in rows]
        labels = [dict(id=r['id'], expected=r.pop('expected'), origins=r.pop('origins'))
                  for r in inputs]
        reg = json.loads(REG.read_bytes())
        self.assertEqual(reg, registration())
        self.assertEqual(reg, dict(count=280, inputs_sha256=hashlib.sha256(encoded(inputs)).hexdigest(),
                                   labels_sha256=hashlib.sha256(encoded(labels)).hexdigest()))
        self.assertEqual(REG.read_bytes(), encoded(reg))
