import json
import unittest
from pathlib import Path
from unittest.mock import mock_open, patch

from evaluation.quality import transfer_cases as tc


def response(c):
    return dict(answer=dict(facts=dict(input_transfer={
        'kind':'input-transfer', 'complete':bool(c['routes']), 'comparison':c['comparison'],
        'routes':c['routes'], 'assumptions':['classroom'], 'reasons':[] if c['routes'] else ['opaque']
    })))


class Transfer(unittest.TestCase):
    def test_registration(self):
        digest, cases = tc.frozen()
        self.assertEqual(digest, '139473636d1f3d658040f4dc4bba105d4f04b1b17e44f361cd3648497dcb6405')
        self.assertEqual(cases, list(tc.fixtures()))
        self.assertEqual(len(set(c['id'] for c in cases)), 160)
        for c in cases:
            def extract(pos):
                file, line, start, end = tc.point(pos)
                self.assertEqual(file, c['file'])
                data = c['source'].encode()
                self.assertEqual(line, data[:start].count(b'\n')+1)
                return data[start:end].decode()
            self.assertEqual(extract(c['receiver']), 'color')
            self.assertEqual(extract(c['entry']), 'paint')
            for r in c['routes']:
                self.assertIn(extract(r['origin']), dict(entry=['paint'],other=['sheet'],
                                                        literal=['7','17','23','31'])[r['relation']])
                self.assertTrue(extract(r['calls'][0]).startswith('dab('))
                for call in r['calls']:
                    self.assertRegex(extract(call), r'^[a-z]+\(.*\)$')

    def test_offline(self):
        digest, cases = tc.frozen()
        index = {(c['file'],c['source']):c for c in cases}
        class Fake:
            def __init__(self, files):
                self.c = index[next(iter(files.items()))]

            def decide(self, req):
                c = self.c
                q = c['receiver']['byteOffset']
                assert req == (c['file'],q['start'],q['end'],'input_transfer',
                               {'entry':dict(file=c['file'], **c['entry']['byteOffset'])})
                return self

            def to_dict(self):
                return response(self.c)

        stream = mock_open()
        with patch.object(tc,'frozen',return_value=(digest,cases)), patch.object(Path,'open',stream), patch.object(Path,'mkdir'):
            tc.collect(Fake, lambda *args:args, 'memory')
        data = ''.join(a.args[0] for a in stream().write.call_args_list)
        with patch.object(tc,'frozen',return_value=(digest,cases)), patch.object(
                Path,'read_bytes',return_value=data.encode()):
            report = tc.score('memory')
        self.assertTrue(report['success'])
        for lang in tc.LANGS:
            self.assertEqual(report['counts'][lang]['score']['correct'],12)
            self.assertEqual(report['counts'][lang]['guard']['passed'],4)

    def test_categories(self):
        c = tc.frozen()[1][6]
        row = json.loads(json.dumps(dict(raw=response(c))))
        fact = row['raw']['answer']['facts']['input_transfer']
        fact['routes'][0]['calls'].reverse()
        self.assertEqual(tc.classify(c,row),'location_error')
        fact['comparison'] = 'mixed'
        self.assertEqual(tc.classify(c,row),'wrong_definite')
        fact.update(complete=False,comparison='unknown',reasons=['opaque'])
        self.assertEqual(tc.classify(c,row),'unresolved')
        self.assertEqual(tc.classify(c,{'exception':'trace'}),'exception')
        self.assertEqual(tc.classify(c,{'raw':{}}),'invalid')
