import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jstring.git_snapshot import read_pair, validate_path


class GitPathTests(unittest.TestCase):
    def test_only_canonical_paths(self):
        self.assertEqual(validate_path("ui/标题 caption.py"), "ui/标题 caption.py")
        for path in ("", "/", "//share/a", "./a", "ui/./a", "ui/../a", "ui//a", "ui/",
                     "a\\b", "C:/a", "ui/.Git/a", ".git", "a\0b", "a\nb", None):
            with self.subTest(path=path), self.assertRaises(ValueError):
                validate_path(path)

    def test_timeout_and_no_git(self):
        for error, reason in ((subprocess.TimeoutExpired("git", 1), "timed out"),
                              (FileNotFoundError(), "cannot run Git")):
            with patch("jstring.git_snapshot.subprocess.run", side_effect=error):
                with self.assertRaisesRegex(ValueError, reason):
                    read_pair(Path("."), None, "HEAD", ["a.py"], max_files=1,
                              max_bytes=100, timeout=1)

    def test_invalid_limits(self):
        for limit in (0, -1, float("inf"), float("nan")):
            with self.assertRaisesRegex(ValueError, "limits"):
                read_pair(Path("."), None, "HEAD", ["a.py"], max_files=1,
                          max_bytes=100, timeout=limit)


@unittest.skipUnless(shutil.which("git"), "Git CLI unavailable")
class GitSnapshotTests(unittest.TestCase):
    label = "ui/标题 caption.py"
    old = 'TITLE = "主页"\r\n'.encode()
    new = 'TITLE = "详情"\r\n'.encode()

    @classmethod
    def setUpClass(cls):
        cls.repo = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))

        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}

        def git(*args, data=b""):
            return subprocess.run(
                ["git", "-c", "user.name=Tests", "-c", "user.email=tests@example.invalid",
                 "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false",
                 "-c", "core.hooksPath=no-hooks", *args],
                cwd=cls.repo, input=data, stdout=subprocess.PIPE, check=True, env=env,
            ).stdout.strip().decode("ascii")

        git("init", "-q")
        (cls.repo / "ui").mkdir()
        (cls.repo / cls.label).write_bytes(cls.old)
        (cls.repo / "old.py").write_bytes(b"old")
        (cls.repo / "same.py").write_bytes(b"same")
        (cls.repo / "unselected.txt").write_bytes(b"x" * 8192)
        git("add", "-A")
        git("commit", "-qm", "before")
        cls.base = git("rev-parse", "HEAD")
        (cls.repo / "old.py").unlink()
        (cls.repo / "-empty.py").write_bytes(b"")
        (cls.repo / cls.label).write_bytes(cls.new)
        git("add", "-A")
        # Store link and gitlink modes without filesystem symlink privileges.
        link = git("hash-object", "-w", "--stdin", data=b"same.py")
        git("update-index", "--add", "--cacheinfo", f"120000,{link},link.py")
        git("update-index", "--add", "--cacheinfo", f"160000,{cls.base},module")
        git("commit", "-qm", "after")
        cls.head = git("rev-parse", "HEAD")
        (cls.repo / cls.label).write_bytes(b"dirty")

    def read(self, *names, base="HEAD~1", head="HEAD", max_files=4, max_bytes=500):
        return read_pair(self.repo, base, head, names, max_files=max_files,
                         max_bytes=max_bytes, timeout=10)

    def test_exact_bytes_immutable_commits_add_delete_and_empty(self):
        with patch.dict(os.environ, GIT_DIR="invalid"), \
                patch("jstring.git_snapshot.subprocess.run", wraps=subprocess.run) as calls:
            pair = self.read(self.label, "old.py", "same.py", "-empty.py")
        self.assertEqual((pair.base_id, pair.head_id), (self.base, self.head))
        self.assertEqual(pair.before, {self.label: self.old, "old.py": b"old", "same.py": b"same"})
        self.assertEqual(pair.after, {self.label: self.new, "-empty.py": b"", "same.py": b"same"})
        self.assertEqual((self.repo / self.label).read_bytes(), b"dirty")
        batches = [c for c in calls.call_args_list if "cat-file" in c.args[0]]
        self.assertEqual(len(batches), 1)
        self.assertEqual(len(batches[0].kwargs["input"].splitlines()), 5)

    def test_exact_revisions_do_not_compute_a_merge_base(self):
        pair = self.read(self.label, base=self.head, head=self.base)
        self.assertEqual(pair.before[self.label], self.new)
        self.assertEqual(pair.after[self.label], self.old)

    def test_empty_baseline_only_reads_head(self):
        pair = self.read(self.label, self.label, base=None, max_files=1, max_bytes=len(self.new))
        self.assertIsNone(pair.base_id)
        self.assertEqual(pair.before, {})
        self.assertEqual(pair.after, {self.label: self.new})

    def test_reject_unavailable_or_non_regular_files_and_invalid_revisions(self):
        for names in ((), ("*.py",), ("missing.py",), ("ui",), ("ui", self.label),
                      ("link.py",), ("module",), ("../old.py",), ("old.py", "missing.py")):
            with self.subTest(names=names), self.assertRaises(ValueError):
                self.read(*names)
        for bad in ("", "no-such-revision", "--help", "HEAD:ui"):
            with self.subTest(rev=bad), self.assertRaises(ValueError):
                self.read(self.label, head=bad)

    def test_limits_precede_blob_loading_and_count_logical_bytes(self):
        with patch("jstring.git_snapshot.subprocess.run", wraps=subprocess.run) as calls:
            with self.assertRaisesRegex(ValueError, "file limit"):
                self.read("old.py", "-empty.py", max_files=1)
            with self.assertRaisesRegex(ValueError, "byte limit"):
                self.read("same.py", max_bytes=7)
        self.assertFalse(any("cat-file" in c.args[0] for c in calls.call_args_list))
        self.assertEqual(self.read("same.py", max_bytes=8).after["same.py"], b"same")
