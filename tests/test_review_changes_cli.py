"""A head scan over only changed files retains unchanged drawing observations."""
import json
import shutil
import subprocess
import sys
from unittest import TestCase, skipUnless

from jstring.git_snapshot import GitPair, read_pair
from jstring.review_delta import changed_sources, scope
from jstring.review_receipt import completed_side
from tests import test_review_cli as cli


@skipUnless(shutil.which("git"), "Git CLI unavailable")
class ChangedFilesCLI(TestCase):
    invoke = cli.ReviewCliTests.invoke

    @classmethod
    def setUpClass(cls):
        cli.ReviewCliTests.setUpClass.__func__(cls)
        cls.paths = ["screen.py","labels.py"]
        cls.pair = read_pair(cls.repo, cls.base, cls.head, cls.paths, max_files=2,
                             max_bytes=32768, timeout=20)
        records = [dict(json.loads(line),file="screen.py") for line in cls.stdin.splitlines()]
        hits = json.dumps(records).encode()
        receipt = dict(schemaVersion=1,
                       before=completed_side(cls.base, cls.pair.before, hits, "3"*64),
                       after=completed_side(cls.head, changed_sources(cls.pair.before, cls.pair.after),
                                            b"[]", "3"*64))
        (cls.client/"hits.json").write_bytes(hits)
        (cls.client/"empty.json").write_bytes(b"[]")
        (cls.client/"files.json").write_text(json.dumps(cls.paths),encoding="utf-8")
        (cls.client/"complete.json").write_text(json.dumps(receipt),encoding="utf-8")
        receipt["after"]["rulesSha256"] = "c"*64
        (cls.client/"mixed.json").write_text(json.dumps(receipt),encoding="utf-8")
        (cls.client/"plan.json").write_bytes(b'{"caption":{"capture":"TITLE","fact":"syntax"}}')
        cls.options = ["--base",cls.base,"--before","hits.json","--after","empty.json",
                       "--after-changes","--scan-receipt","complete.json"]

    def test_only_the_two_committed_revisions_determine_scope(self):
        cmd = [sys.executable,"-B","-m","jstring","review-scope","--repo",str(self.repo),"--base",self.base]
        for args, expect in ((self.paths, dict(schemaVersion=1, base=self.base, head=self.head,
                                              scan=["labels.py"], reuse=["screen.py"], removed=[])),
                             (["--scan-only","--files-from","files.json"], ["labels.py"])):
            result = subprocess.run([*cmd,*args],cwd=self.client,env=self.env,capture_output=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout),expect)

    def test_zero_hit_delta_still_reports_changed_dependency(self):
        actual = self.invoke(*self.options,"--capture","TITLE","--include-values")
        full = self.invoke("--base",self.base,"--before","hits.json","--after","after.ndjson",
                           "--capture","TITLE","--include-values")
        self.assertEqual(actual.pop("recordReuse"),dict(baseRecords=3,reusedRecords=3,
                         changedRecords=0,headRecords=3,changedFiles=1))
        self.assertEqual(actual.pop("scanReceipt")["sides"],2)
        self.assertEqual(actual,full)
        self.assertEqual(actual["items"][0]["status"], "impacted")

    def test_context_and_rule_plan_keep_scope_outside_facts(self):
        for options in (("--plan","plan.json"),("--capture","TITLE")):
            for fmt in ("context","context-pages"):
                rows = self.invoke(*self.options,*options,"--format",fmt,pages=True)
                self.assertTrue(rows)
                for line in rows:
                    self.assertEqual(json.loads(line)["recordReuse"]["reusedRecords"],3)

    def test_mismatched_rules_files_counts_and_stale_hits_reject_without_partial_output(self):
        self.invoke(*self.options[:-1],"mixed.json","--capture","TITLE",error="rules differ")
        self.invoke(*self.options,"--max-records","5","--capture","TITLE",error="record limit")
        self.invoke("--base",self.base,"--capture","TITLE","--after-changes",error="--before")
        self.invoke("--base",self.base,"--capture","TITLE","--before","stale.json","--after-changes",
                    "--after","empty.json",error="before record")
        self.invoke("--base",self.base,"--capture","TITLE","--before","hits.json","--after","empty.json",
                    "--scan-receipt","complete.json",error="does not match")


class HeaderScope(TestCase):
    def test_same_header_new_language_and_renamed_file(self):
        old = {"draw.c":b'#include "paint.h"\n', "paint.h":b"int shade(void);\n",
               "old.py":b"pass\n", "spare.ts":b""}
        new = {"draw.cpp":old["draw.c"], "paint.h":old["paint.h"],
               "new.py":old["old.py"], "spare.ts":b""}
        data = scope(GitPair("a"*40,"b"*40,old,new))
        self.assertEqual(data["scan"],["draw.cpp","new.py","paint.h"])
        self.assertEqual(data["reuse"],["spare.ts"])
        self.assertEqual(data["removed"],["draw.c","old.py"])
        self.assertEqual(changed_sources(old,old),{})
