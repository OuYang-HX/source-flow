"""A large selection uses one process and exact, length-delimited frames."""
from io import BytesIO
from pathlib import Path
import shutil
import subprocess
from unittest import TestCase, skipUnless
from unittest.mock import MagicMock, patch

from jstring import git_snapshot as git
from tests import test_git_snapshot as original
from tests.test_snapshot_payloads import frame


class Inputs(BytesIO):
    def __init__(self):
        self.widths = []
        super().__init__()

    def write(self, b):
        self.widths.append(len(b))
        return super().write(b)

    def close(self):
        if not self.closed:
            self.reply = self.getvalue()
        super().close()


class StreamTests(TestCase):
    def test_binary_writes_and_end_marker(self):
        pieces = {("%064x" % i).encode(): b"\0\n" * i for i in range(19)}
        sizes = {k: len(v) for k, v in pieces.items()}
        src, dest = Inputs(), BytesIO(b"".join(frame(k, v) for k, v in pieces.items()))
        self.assertEqual(git._frames(src, dest, sizes), pieces)
        self.assertEqual(src.reply.splitlines(), list(pieces))
        self.assertTrue(src.closed)
        self.assertEqual(src.widths, [455, 455, 325])

    def test_incomplete_wrong_or_surplus_frames(self):
        a, b = b"a"*40, b"b"*40
        x, y = frame(a, b"xy"), frame(b, b"z")
        for rows in (x, y+x, x+y+b"x", x+y[:-1], x+y[:-1]+b"!", x+frame(b, b"more"), x+x):
            with self.subTest(tail=rows[-5:]), self.assertRaisesRegex(ValueError, "incomplete"):
                git._frames(Inputs(), BytesIO(rows), {a: 2, b: 1})
        for sizes in ({a: -1}, {b"x\n": 0}, {b"z"*40: 0}):
            with self.assertRaisesRegex(ValueError, "incomplete"):
                git._frames(Inputs(), BytesIO(), sizes)

    def test_process_failures_have_no_partial_answer(self):
        oid = b"a"*40
        process = MagicMock()
        process.__enter__.return_value = process
        process.poll.return_value = None
        process.stdin = Inputs()
        process.stdout = BytesIO(frame(oid, b"abc"))
        process.wait.return_value = 1
        with patch.object(git.subprocess, "Popen", return_value=process):
            with self.assertRaisesRegex(ValueError, "git cat-file failed"):
                git._Git(Path("."), 3).stream_blobs({oid: 3})
            process.kill.assert_called_once()
        for exc, reason in [(OSError("no git"), "cannot run Git"), (subprocess.TimeoutExpired("git", 1), "timed out")]:
            with patch.object(git.subprocess, "Popen", side_effect=exc), self.assertRaisesRegex(ValueError, reason):
                git._Git(Path("."), 3).stream_blobs({oid: 3})

    def test_original_clock_and_blocked_read(self):
        oid = b"c"*40
        with patch.object(git, "monotonic", side_effect=[1, 20]), patch.object(git.subprocess, "Popen") as popen:
            with self.assertRaisesRegex(ValueError, "timed out"):
                git._Git(Path("."), 5).stream_blobs({oid: 0})
            popen.assert_not_called()
        proc = MagicMock()
        proc.__enter__.return_value = proc
        proc.poll.return_value = None
        proc.stdin = Inputs()
        proc.stdout = BytesIO()
        timer = MagicMock()

        def expire(left, stop):
            self.assertGreater(left, 0)
            self.assertLessEqual(left, 3)
            timer.start.side_effect = stop
            return timer

        with patch.object(git.subprocess, "Popen", return_value=proc), patch("threading.Timer", side_effect=expire):
            with self.assertRaisesRegex(ValueError, "timed out"):
                git._Git(Path("."), 3).stream_blobs({oid: 0})
            proc.kill.assert_called()
            timer.cancel.assert_called_once()
            timer.join.assert_called_once()


@skipUnless(shutil.which("git"), "Git CLI unavailable")
class ActualSnapshot(TestCase):
    setUpClass = classmethod(original.GitSnapshotTests.setUpClass.__func__)
    read = original.GitSnapshotTests.read
    label, old, new = original.GitSnapshotTests.label, original.GitSnapshotTests.old, original.GitSnapshotTests.new

    def test_shared_blobs_use_one_reader(self):
        paths = self.label, "same.py", "old.py", "-empty.py"
        control = self.read(*paths)
        with patch.object(git, "_BLOB_BATCH_BYTES", 1), patch.object(
                subprocess, "Popen", wraps=subprocess.Popen) as commands:
            actual = self.read(*paths)
        self.assertEqual(control, actual)
        self.assertIs(actual.before["same.py"], actual.after["same.py"])
        calls = [row for row in commands.call_args_list if "cat-file" in row.args[0]]
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0].args[0][-1], "--batch")
        self.assertEqual(calls[0].kwargs["env"]["GIT_NO_LAZY_FETCH"], "1")
