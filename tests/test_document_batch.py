from unittest import TestCase

from evaluation.quality import document_batch as suite
from evaluation.quality.scaling import read


class DocumentBatch(TestCase):
    def test_preserved_queue_and_decisions(self):
        times = suite.observations()
        for groups in times.values():
            self.assertEqual(len(groups),6)
        for phase,expected in (("before","280d023e95915a924df006ddd6587144b313acf4c722996cb51d6352eb7bcd32"),
                               ("after","911b33674c5fc5ff1e7065a7ff790d995067806024b07a9c1b72fb2eebed5d74")):
            self.assertEqual(read(suite.ROOT/f"linux-{phase}.json")["engine"],expected)
        for inputs,_ in suite.workloads().values():
            self.assertEqual(len(inputs[1]),36)
