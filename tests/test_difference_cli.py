"""The optional difference flag works through the actual Git command."""
import json
from unittest import TestCase

from tests import test_review_contract_cli as cli


class DifferenceCLI(TestCase):
    setUpClass = classmethod(cli.ContractCLI.setUpClass.__func__)
    invoke = cli.ContractCLI.invoke

    def test_with_contract(self):
        code, out, err = self.invoke('{"boundary":"snapshot","returns":"expressions"}',
                                     "--explain-differences", "--format", "context-pages")
        self.assertEqual(code, 0, err)
        page = json.loads(out)
        item, = page["items"]
        self.assertTrue(page["contractApplied"])
        self.assertIn(item["difference"]["kind"], ("evidence", "unmapped", "result"))
        self.assertEqual(item["difference"]["fact"], "argument_sources")
        self.assertEqual(item["difference"]["after"]["file"], "a.py")
        self.assertNotIn("source", item["difference"])
        self.assertNotIn("value", item["difference"])

    def test_default_is_unchanged(self):
        code, out, err = self.invoke('{"returns":"parameters"}')
        self.assertEqual(code, 0, err)
        report = json.loads(out)
        self.assertNotIn("explainDifferences", report)
        self.assertNotIn("difference", report["items"][0])
