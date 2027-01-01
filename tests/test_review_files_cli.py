"""File lists, explicit paths and pairs share the same Git reader and budgets."""
import argparse
import json
from unittest import TestCase
from unittest.mock import patch

from jstring import review_cli
from jstring.review_files import MAX_BYTES
from tests import test_review_contract_cli as cli


class ReviewFileListCLI(TestCase):
    @classmethod
    def setUpClass(cls):
        cli.ContractCLI.setUpClass.__func__(cls)
        cls.parser = argparse.ArgumentParser()
        review_cli.add_review(cls.parser.add_subparsers())
        cls.file = cls.repo / "paths.json"
        cls.data = b'["a.py"]\n'
        cls.file.write_bytes(cls.data)
        (cls.repo / "after.json").write_bytes(cls.after)

    def run_review(self, *args):
        options = self.parser.parse_args(["review", "--repo", str(self.repo), "--base", self.base, *args])
        with patch("jstring.review_cli._write_output") as write:
            self.assertEqual(options.run(options), 0)
            return json.loads(write.call_args.args[0])

    def test_matches_positional_and_shares_the_input_quota(self):
        before, after = (str(self.repo / (k + ".json")) for k in ("before", "after"))
        source = ["--files-from", str(self.file)]
        explicit = ["--before", before, "--after", after, "--capture", "X"]
        for opts in (["--units"], explicit):
            self.assertEqual(self.run_review(*opts, *source), self.run_review(*opts, "--", "a.py"))
        total = len(self.data) + len(self.before) + len(self.after)
        self.run_review(*explicit, *source, "--input-bytes", str(total))
        with self.assertRaisesRegex(ValueError, "byte limit"):
            self.run_review(*explicit, *source, "--input-bytes", str(total-1))

    def test_invalid_lists_do_not_read_git_or_stdin(self):
        invalid = self.repo / "multiple.json"
        invalid.write_bytes(b'["a.py","b.py"]')
        big = self.repo / "oversize.json"
        big.write_bytes(self.data.ljust(MAX_BYTES + 1))
        for extra in ([], ["--files-from", "-"], ["--files-from", str(self.file), "a.py"],
                      ["--files-from", str(invalid), "--max-files", "1"], ["--files-from", str(big)]):
            with self.subTest(args=extra), patch("jstring.git_snapshot.read_pair") as read, patch(
                    "jstring.review_cli.sys.stdin") as stdin:
                with self.assertRaisesRegex(ValueError, "files-from"):
                    self.run_review("--units", *extra)
                read.assert_not_called()
                self.assertFalse(stdin.mock_calls)
