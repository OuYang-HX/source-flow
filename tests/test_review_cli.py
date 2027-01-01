"""End-to-end review from a client directory separate from the source repository."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

if __package__:
    from .test_review import rows
else:
    from test_review import rows


ROOT = Path(__file__).resolve().parents[1]
SCREEN = '''import labels

def render(runtime):
    caption(labels.TITLE)
    caption("固定文字")
    caption(runtime)
'''.encode()


@unittest.skipUnless(shutil.which("git"), "Git CLI unavailable")
class ReviewCliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        cls.repo = root / "ui repo"
        cls.client = root / "client"
        cls.repo.mkdir()
        cls.client.mkdir()
        cls.env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        cls.env.update(PYTHONPATH=str(ROOT), PYTHONUTF8="1")

        def git(*args):
            return subprocess.run(
                ["git", "-c", "user.name=Tests", "-c", "user.email=tests@example.invalid",
                 "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false",
                 "-c", "core.hooksPath=no-hooks", *args],
                cwd=cls.repo, env=cls.env, check=True, stdout=subprocess.PIPE,
            ).stdout.strip().decode("ascii")

        git("init", "-q")
        (cls.repo / "screen.py").write_bytes(SCREEN)
        for title in ("主页", "详情"):
            (cls.repo / "labels.py").write_bytes(f'TITLE = "{title}"\n'.encode())
            git("add", "screen.py", "labels.py")
            git("commit", "-qm", "update title")
        cls.base = git("rev-parse", "HEAD~1")
        cls.head = git("rev-parse", "HEAD")
        (cls.repo / "labels.py").write_bytes('TITLE = "未提交"\n'.encode())
        (cls.repo / "screen.py").write_bytes(b"# Uncommitted screen\n")

        hits = rows({"./screen.py": SCREEN})
        cls.stdin = b"".join((json.dumps(row, ensure_ascii=False) + "\n").encode() for row in hits)
        (cls.client / "before.json").write_bytes(json.dumps(hits).encode())
        (cls.client / "after.ndjson").write_bytes(cls.stdin)
        (cls.client / "stale.json").write_bytes(json.dumps([dict(hits[0], text="old")]).encode())
        (cls.client / "rules.json").write_bytes(b'{"caption":"$TITLE"}')

    def invoke(self, *args, error=None, pages=False):
        result = subprocess.run(
            [sys.executable, "-B", "-m", "jstring", "review", "--repo", str(self.repo),
             *args, "--", "screen.py", "labels.py"],
            cwd=self.client, env=self.env, input=self.stdin, capture_output=True, timeout=30,
        )
        stderr = result.stderr.decode("utf-8")
        self.assertEqual(result.returncode, 2 if error else 0, stderr)
        if error:
            self.assertIn(error, stderr)
            self.assertEqual(result.stdout, b"")
        elif pages:
            return result.stdout.splitlines(keepends=True)
        else:
            return json.loads(result.stdout)

    def test_rule_plan_reads_both_snapshots_and_rejects_missing_rules(self):
        plan = self.client / "plan.json"
        plan.write_text('{"caption":{"capture":"TITLE","fact":"syntax"}}',encoding="utf-8")
        args = ("--base","HEAD~1","--head",self.head,"--before","before.json","--plan",plan.name)
        report = self.invoke(*args)
        self.assertEqual((report["kind"],report["mode"],report["records"]),("rule-plan","paired",6))
        self.assertEqual(report["groups"][0]["rules"],["caption"])
        pages = self.invoke(*args,"--pair-by-anchor","identifier","--format","context-pages",pages=True)
        self.assertEqual(json.loads(pages[0])["context"]["head"],self.head)
        self.assertEqual(json.loads(pages[0])["context"]["anchorPairing"]["edits"],"identifier")
        plan.write_text('{"other":{"match":true,"fact":"syntax"}}',encoding="utf-8")
        self.invoke(*args,error="unconfigured ruleId")

    def test_multi_question_plan_keeps_the_input_limit_and_selection(self):
        plan = self.client / "questions.json"
        plan.write_text('{"caption":[{"capture":"TITLE","fact":"syntax"},'
                        '{"match":true,"fact":"syntax"}]}',encoding="utf-8")
        args = ("--base","HEAD~1","--head",self.head,"--before","before.json","--plan",plan.name)
        report = self.invoke(*args,"--max-records","6")
        self.assertEqual((report["records"],report["queries"],report["summary"]["total"]),(6,12,6))
        pages = self.invoke(*args,"--format","context-pages",pages=True)
        self.assertEqual([json.loads(p)["group"]["questionIndex"] for p in pages],[[0],[1]])
        self.invoke(*args,"--max-records","5",error="record limit exceeded")
        plan.write_text('{"caption":[{"match":true,"fact":"syntax"},'
                        '{"capture":"MISSING","fact":"syntax"}]}',encoding="utf-8")
        self.invoke(*args,"--format","context-pages",error="after record 1")

    def test_paired_array_and_ndjson_at_exact_commits(self):
        report = self.invoke("--base", "HEAD~1", "--head", self.head, "--before", "before.json",
                             "--after", "after.ndjson", "--bindings", "rules.json", "--include-values")
        self.assertEqual((report["mode"], report["base"], report["head"]), ("paired", self.base, self.head))
        self.assertEqual(report["changedFiles"], ["labels.py"])
        changed, stable, unknown = report["items"]
        self.assertEqual(changed["status"], "impacted")
        self.assertEqual(changed["file"], "screen.py")
        self.assertEqual(changed["before"]["values"], ["主页"])
        self.assertEqual(changed["after"]["values"], ["详情"])
        self.assertFalse(stable["needsReview"])
        self.assertEqual(unknown["after"]["kind"], "unknown")
        self.assertTrue(unknown["needsReview"])

    def test_default_stdin_and_explicit_stdin_context(self):
        args = ("--base", self.base, "--capture", "TITLE")
        report = self.invoke(*args)
        self.assertEqual(report["mode"], "mapped")
        self.assertEqual(report["summary"]["byStatus"], {"impacted": 1, "unchanged": 1, "unresolved": 1})
        self.assertNotIn("values", report["items"][0]["after"])
        context = self.invoke(*args, "--after", "-", "--format", "context")
        self.assertEqual(context["summary"], report["summary"])
        self.assertEqual(context["omitted"], 0)
        self.assertEqual([i["status"] for i in context["items"]], ["impacted", "unresolved"])
        self.assertTrue(context["items"][0]["after"]["evidence"])
        for text in ("主页", "详情", "未提交", "固定文字", "caption(", "labels.TITLE", self.repo.name):
            self.assertNotIn(text, json.dumps(context, ensure_ascii=False))

    def test_context_pages_include_every_item_in_order(self):
        args = ("--base", self.base, "--capture", "TITLE", "--format", "context-pages")
        pages = self.invoke(*args, "--context-bytes", "1100", pages=True)
        self.assertTrue(all(len(data) <= 1100 and data.endswith(b"\n") for data in pages))
        self.assertEqual([json.loads(page)["omitted"] for page in pages], [1, 0])
        self.invoke(*args, "--context-bytes", "350", error="context byte limit")

    def test_invalid_input_and_combined_limits_fail_without_partial_output(self):
        self.invoke("--capture", "TITLE", "--before", "before.json", error="--before requires --base")
        args = ("--base", self.base, "--capture", "TITLE")
        self.invoke(*args, "--before", "stale.json", error="before record 1")
        self.invoke(*args, "--before", "-", error="only one JSON input")
        self.invoke(*args, "--format", "context", "--include-values", error="--include-values")
        self.invoke(*args, "--before", "before.json", "--max-records", "5", error="record limit")
        self.invoke("--bindings", "rules.json", "--input-bytes", str(len(self.stdin)),
                    error="JSON input byte limit")
