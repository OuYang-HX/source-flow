from hashlib import sha256
import unittest
from unittest.mock import patch

from evaluation.quality import swatch_read_cost as reader


class ArchiveReadTimingTests(unittest.TestCase):
    def test_both_views_have_identical_consumers(self):
        with patch.object(reader.lesson_probe, "sources", return_value={"u": b"blue"}), \
             patch.object(reader.swatch_sources, "sources", return_value={
                 "u": dict(source="blue", providers=[], parents=[])}), \
             patch.object(reader, "perf_counter_ns", side_effect=range(48)):
            result = reader.measure(None)
        observations = dict(anchors={"u": {"sha256": sha256(b"blue").hexdigest()}},
                            manifest={"u": dict(providers=[], parents=[])})
        self.assertEqual(reader.summarize(result, observations)["ratio"], 1)
        self.assertEqual([v["mode"] for v in result["records"][:4]],
                         ["consumers", "withClasses", "withClasses", "consumers"])
        for key, value in (("ns", True), ("pair", 2), ("manifest", "3" * 64), ("files", "1" * 64)):
            with patch.dict(result["records"][0], {key: value}), self.assertRaises(ValueError):
                packet = dict(result)
                packet.pop("checksum")
                packet["checksum"] = reader._digest(packet)
                reader.summarize(packet, observations)
