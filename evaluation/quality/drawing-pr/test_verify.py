import unittest
from pathlib import Path
from verify import verify

class Review(unittest.TestCase):
    def test_damage(self):
        raw = Path('raw.jsonl').read_bytes()
        for damaged in (raw.split(b'\n',1)[1], raw+raw,
                        raw.replace(b'"ok":true',b'"ok":false',1),
                        raw.replace(b'Solved',b'Broken',1),
                        raw.replace(b'"digest":"',b'"digest":"f',1)):
            with self.assertRaises(ValueError):
                verify(damaged)
