"""Cross-platform Git and CLI boundary for a single contract on two sides."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tests.test_review_contract import PY, record


class ContractCLI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        cls.env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        cls.env.update(PYTHONUTF8="1", PYTHONPATH=str(Path(__file__).resolve().parents[1]))

        def git(*args):
            return subprocess.check_output([
                "git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false",
                "-c", "core.hooksPath=no-hooks", *args], cwd=cls.repo, env=cls.env)

        git("init", "--quiet")
        for i, source in enumerate((PY, PY.replace("return y", "return x"))):
            (cls.repo / "a.py").write_bytes(source.encode())
            git("add", "--", "a.py")
            git("commit", "-qm", f"paper {i}")
            row = record("a.py", source, "dot")
            if not i:
                cls.base = git("rev-parse", "HEAD").decode().strip()
                cls.before = json.dumps([row]).encode()
                (cls.repo / "before.json").write_bytes(cls.before)
            else:
                cls.after = (json.dumps(row)+"\n").encode()
        (cls.repo / "a.py").write_bytes(b"# working tree is not input\n")

    def invoke(self, *options, whole=False):
        result = subprocess.run(
            [sys.executable, "-B", "-m", "jstring", "review", "--base", self.base,
             "--before", "before.json", *(["--match"] if whole else ["--capture", "X"]),
             "--facts", "argument_sources",
             "--contract", *options, "--", "a.py"],
            cwd=self.repo, input=self.after, env=self.env, capture_output=True, timeout=30)
        return result.returncode, result.stdout, result.stderr.decode()

    def test_budget_includes_contract_and_records(self):
        contract = '{"returns":"parameters"}'
        total = len(self.after)+len(self.before)+len(contract)
        args = (contract, "--format", "context-pages", "--input-bytes")
        code, out, err = self.invoke(*args, str(total))
        self.assertEqual(code, 0, err)
        page = json.loads(out)
        self.assertTrue(page["contractApplied"])
        self.assertEqual(page["summary"]["byStatus"], {"impacted": 1})
        self.assertEqual(page["items"][0]["after"]["facts"]["argument_sources"]["terminals"],
                         {"literal": 1})
        code, out, err = self.invoke(*args, str(total-1))
        self.assertEqual((code, out), (2, b""))
        self.assertIn("byte limit", err)

    def test_duplicate_keys_and_position_dependent_options(self):
        for text in ('{"returns":"parameters","returns":"parameters"}',
                     '{"site":{"start":5,"end":7}}', '{"maximum":1.25}', '{broken'):
            with self.subTest(text=text):
                code, out, err = self.invoke(text)
                self.assertEqual((code, out), (2, b""))
                self.assertNotIn("Traceback", err)

    def test_whole_match(self):
        code, out, err = self.invoke('{"returns":"parameters"}', whole=True)
        self.assertEqual(code, 0, err)
        item, = json.loads(out)["items"]
        self.assertEqual((item["status"], item["capture"]), ("impacted", "@match"))
