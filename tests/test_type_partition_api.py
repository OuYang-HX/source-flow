"""The explicit domain belongs to the caller. Review summaries carry counts only."""
import unittest

from jstring import Inspector
from jstring.inspection import STANDARD
from jstring.review_context import _fact_summary


class TypePartitionRequests(unittest.TestCase):
    def setUp(self):
        self.source = "def paint(x):\n    return isinstance(x, int)"
        self.view = Inspector({"tone.py":self.source})

    def ask(self,**contract):
        return self.view.assess("tone.py",0,len(self.source),fact="type_partitions",contract=contract)

    def test_extra_types_reorder_and_summary(self):
        self.assertNotIn("type_partitions",STANDARD)
        for names,expected,actual in [(["bool","int","str"],"010","110"),(["float","int","bool"],"010","011")]:
            report = self.ask(axes=[names],accepted=expected)
            answer = report["facts"]["type_partitions"]
            self.assertEqual(answer["trueBits"],actual)
            self.assertEqual(answer["acceptance"]["extraWitness"],["bool"])
            self.assertEqual(answer["acceptance"]["missingCount"],0)
            info = _fact_summary(report)["facts"]["type_partitions"]
            self.assertEqual(info["acceptance"],{"matches":False,"extraCount":1,"missingCount":0})
            self.assertEqual((info["probes"],info["parameters"]),(1,1))
            self.assertTrue({"trueBits","trueWitness","falseBits","falseWitness"}.isdisjoint(info))
            self.assertNotIn("acceptance",_fact_summary(self.ask(axes=[names]))["facts"]["type_partitions"])
            self.assertIsNone(self.ask(axes=[names])["facts"]["type_partitions"]["acceptance"])

    def test_unknown_and_rejections_do_not_supply_a_policy(self):
        bare = self.view.at("tone.py",0,len(self.source),facts="type_partitions")
        self.assertFalse(bare["facts"]["type_partitions"]["complete"])
        self.assertNotIn("acceptance",_fact_summary(bare)["facts"]["type_partitions"])
        for axis in ([],["bool","bool"],["integer"],["number","undefined"]):
            report = self.ask(axes=[axis])
            self.assertFalse(report["facts"]["type_partitions"]["complete"])
            self.assertTrue(report["facts"]["type_partitions"]["reasons"])
            self.assertNotIn("acceptance",_fact_summary(report)["facts"]["type_partitions"])
        for invalid in (None,42,"bool",[[False]],[[""]],[["x"*17]],[["int"]]*5,[["int"]*8]):
            with self.assertRaises(ValueError):
                self.ask(axes=invalid)
        with self.assertRaises(ValueError):
            self.ask(axes=[["int"]],accepted="x")
        with self.assertRaises(ValueError):
            self.ask(axes=[["int"]],extra=[])
