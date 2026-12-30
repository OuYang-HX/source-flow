import unittest

from evaluation.quality import wire_cost as cost


def specimen():
    files, rows = cost.examples.examples()
    reference, bad = cost.examples.reference(files, rows)
    controls = {}
    for n in cost.COPIES:
        source = ("\n".join(rows) + "\n").encode() * n
        controls[n] = dict(rows=len(rows)*n, inputBytes=len(source), outputBytes=100*len(rows)*n,
                           source=cost.sha256(source).hexdigest(), answers=str(n).zfill(64))
    records = [dict(metric=m, round=i, copies=n, window=w, reading=10+i, answers=controls[n]["answers"])
               for m, count in cost.SAMPLES.items() for i in range(count) for n, w in cost.ordered(i)]
    return dict(engine="specimen", controls=list(controls.values()), records=records,
                reasons=cost.examples.validate(reference, bad))


class StreamCostTests(unittest.TestCase):
    def test_each_group_rotates(self):
        for index in range(6):
            self.assertEqual(set(cost.ordered(index)), set(cost.GROUPS))
            self.assertEqual(cost.ordered(index)[::-1], cost.ordered(index + 6))
        self.assertEqual({cost.ordered(i)[0] for i in range(6)}, set(cost.GROUPS))

    def test_summary(self):
        data = specimen()
        summary = cost.summarize(data, "specimen")
        self.assertEqual(len(summary["results"]), 6)
        for row in summary["results"]:
            self.assertEqual((row["medianNs"], row["p95Ns"], row["peakBytes"]), (15.5, 21, 11.5))
        for key, wrong in (("reading", True), ("reading", 0), ("window", 32), ("answers", "")):
            first = data["records"][0]
            with self.subTest(key=key), self.assertRaises(ValueError):
                cost.summarize(dict(data, records=[{**first, key: wrong}, *data["records"][1:]]), "specimen")
        with self.assertRaises(ValueError):
            cost.summarize(dict(data, records=data["records"][:-1]), "specimen")
        with self.assertRaises(ValueError):
            cost.summarize(data, "another")

    def test_counting_output_retains_no_stream(self):
        sink = cost._Digest()
        self.assertEqual(sink.write(b"ab"), 2)
        self.assertEqual(sink.write(b"cd"), 2)
        self.assertEqual(sink.size, 4)
        self.assertEqual(sink.digest.digest(), cost.sha256(b"abcd").digest())
