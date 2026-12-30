import json
from pathlib import Path
import tempfile
import unittest
import shutil
from verify import verify,normalize
from register import generate,check

class Tests(unittest.TestCase):
    def test_registration(self):
        check()
        cases=generate()
        self.assertEqual(len(cases),26)
        for c in cases.values():
            raw=c['source'].encode()
            for hit in c['hits']:
                a,b=hit['cap']
                self.assertEqual(raw[a-10:a],b'drawWidth(')
                self.assertEqual(raw[b:b+1],b')')
                if 'last' not in hit:continue
                def word(pair):return raw[slice(*pair)]
                self.assertEqual(word([a,b]),word(hit['last']))
                spans=[d for d,_,_ in hit['graph']]
                self.assertIn(hit['last'],spans)
                for d,param,edges in hit['graph']:
                    if param:self.assertEqual(edges,[])
                    for use,target in edges:
                        self.assertIn(target,spans)
                        self.assertEqual(word(use),word(target))
    def test_bad_hash_and_order(self):
        with tempfile.TemporaryDirectory(dir='.') as tmp:
            out=Path(tmp)/'copy'
            shutil.copytree('run',out)
            file=out/'rust.jsonl'
            lines=file.read_bytes().splitlines()
            for key,value in [('sha256',''),('again',True),('round',8),('ns',0)]:
                first=json.loads(lines[0]);first[key]=value
                file.write_bytes(b'\n'.join([json.dumps(first).encode(),*lines[1:]]))
                with self.assertRaises(AssertionError):verify(out)
    def test_python_incomplete(self):
        self.assertIsNone(normalize({'slice':{'complete':False},'reaching':{}},[1,2]))

if __name__=='__main__':unittest.main()
