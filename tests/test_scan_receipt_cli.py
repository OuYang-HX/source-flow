"""Optional consistency check at the Git, record and report boundaries."""
import json
import subprocess
import sys
from unittest import TestCase

from jstring.git_snapshot import read_pair
from jstring.review_receipt import completed_side
from tests import test_review_contract_cli as cli


class ScanReceiptCli(TestCase):
    contract = '{"returns":"parameters"}'
    invoke = cli.ContractCLI.invoke

    @classmethod
    def setUpClass(cls):
        cli.ContractCLI.setUpClass.__func__(cls)
        cls.pair = read_pair(cls.repo, cls.base, "HEAD", ["a.py"], max_files=1, max_bytes=16384, timeout=15)
        cls.rules = "e" * 64
        cls.receipt = dict(schemaVersion=1,
                           before=completed_side(cls.base, cls.pair.before, cls.before, cls.rules),
                           after=completed_side(cls.pair.head_id, cls.pair.after, cls.after, cls.rules))
        cls.original = json.dumps(cls.receipt).encode()
        (cls.repo / "receipt.json").write_bytes(cls.original)

    def test_full_and_context_results_keep_only_the_summary(self):
        for fmt in ("report", "context", "context-pages"):
            with self.subTest(fmt=fmt):
                args = self.contract, "--format", fmt
                code, base, err = self.invoke(*args)
                self.assertEqual(code, 0, err)
                code, out, err = self.invoke(*args, "--scan-receipt", "receipt.json")
                self.assertEqual(code, 0, err)
                decoded = json.loads(out)
                self.assertEqual(decoded.pop("scanReceipt"), dict(schemaVersion=1, status="consistent", sides=2))
                self.assertEqual(decoded, json.loads(base))
                self.assertNotIn(self.rules.encode(), out)

    def test_receipt_shares_budget_and_stdin(self):
        total = len(self.before) + len(self.after) + len(self.contract) + len(self.original)
        args = self.contract, "--scan-receipt", "receipt.json", "--input-bytes"
        code, _, err = self.invoke(*args, str(total))
        self.assertEqual(code, 0, err)
        for options in ((*args, str(total-1)), (self.contract, "--scan-receipt", "-"),
                        (self.contract, "--scan-receipt", "receipt.json", "--max-records", "1")):
            code, out, err = self.invoke(*options)
            self.assertEqual((code, out), (2, b""), err)
            self.assertNotIn("Traceback", err)

    def test_empty_stream_requires_matching_declaration(self):
        receipt = dict(self.receipt, before=None)
        run = [sys.executable, "-B", "-m", "jstring", "review", "--scan-receipt", "current.json"]
        for valid in (False, True):
            if valid:
                receipt["after"] = completed_side(self.pair.head_id, self.pair.after, b"", self.rules)
            (self.repo / "current.json").write_bytes(json.dumps(receipt).encode())
            proc = subprocess.run([*run, "--match", "a.py"], input=b"", capture_output=True,
                                  cwd=self.repo, env=self.env, timeout=30)
            if valid:
                self.assertEqual(proc.returncode, 0, proc.stderr)
                report = json.loads(proc.stdout)
                self.assertEqual(report["scanReceipt"]["sides"], 1)
                self.assertEqual(report["summary"]["total"], 0)
            else:
                self.assertEqual((proc.returncode, proc.stdout), (2, b""), proc.stderr)
                self.assertIn(b"scan receipt", proc.stderr)

    def test_declared_failure_stops_before_output(self):
        invalid = dict(self.receipt, before=dict(self.receipt["before"], status="incomplete"))
        (self.repo / "partial.json").write_bytes(json.dumps(invalid).encode())
        code, out, err = self.invoke(self.contract, "--scan-receipt", "partial.json", "--format", "context-pages")
        self.assertEqual((code, out), (2, b""), err)
        self.assertIn("scan receipt", err)
        self.assertNotIn(self.rules, err)
