import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[1] / 'evaluation/quality/receiver_cost.py'
spec = importlib.util.spec_from_file_location('receiver_cost', path)
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)


class ReceiverCostTests(unittest.TestCase):
    def test_answers(self):
        for case, counts in [('single', (1, 1)), ('joined', (0, 1)), ('open', (0, 0))]:
            src, spans = bench.fixture(case)
            self.assertEqual(len(set(spans)), 100)
            self.assertTrue(all(src[a:b] == 'w' for a, b in spans))
            for key, count in zip(bench.FACTS, counts, strict=True):
                with self.subTest(case=case, key=key):
                    self.assertEqual(bench.measure(src, spans[:1], case, key)['complete'], count)

    def test_wrong_answer_order_or_size(self):
        src, spans = bench.fixture('single')
        spans = spans[:2]
        key = bench.FACTS[0]
        rows = bench.Inspector({bench.FILE: src}).at_many(bench.FILE, spans, facts=key)
        for invalid in (rows[::-1], rows[:1], rows + rows):
            with self.assertRaises(ValueError):
                bench.check(invalid, spans, 'single', key)
        rows[1]['facts'][key]['values'] = [4]
        with self.assertRaises(ValueError):
            bench.check(rows, spans, 'single', key)

    def test_schedule(self):
        rows = [dict(round=r, case=c, queries=n, fact=k, cold_ns=200, reuse_ns=100,
                     complete=0, source_sha256='a', result_sha256='b')
                for r, c, n, k in bench.schedule(2)]
        self.assertEqual(len(rows), 24)
        self.assertEqual(rows[0]['fact'], rows[13]['fact'])
        self.assertEqual(len(bench.summarize(rows, 2)), 12)
        for invalid in (rows[:-1], rows[::-1], rows + rows[:1]):
            with self.assertRaises(ValueError):
                bench.summarize(invalid, 2)
        rows[13]['result_sha256'] = 'changed'
        with self.assertRaises(ValueError):
            bench.summarize(rows, 2)


if __name__ == '__main__':
    unittest.main()
