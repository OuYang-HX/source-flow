"""Exercise Git batch framing without a repository or Git process."""
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import call, patch

from jstring import git_snapshot as snapshot


def frame(oid, body):
    return oid + b" blob %d\n" % len(body) + body + b"\n"


class SnapshotPayloadTests(unittest.TestCase):
    def test_boundary_includes_framing_and_oversized_blob_stands_alone(self):
        a, b, c, d = (letter * 40 for letter in (b"a", b"b", b"c", b"d"))
        bodies = {a: b"", b: b"\n\x00", c: b"x" * 150, d: b"end"}
        sizes = {oid: len(body) for oid, body in bodies.items()}
        limit = len(frame(a, bodies[a])) + len(frame(b, bodies[b]))
        git = snapshot._Git(Path("."), 10)

        def respond(command, option, *, data):
            return b"".join(frame(oid, bodies[oid]) for oid in data.splitlines())

        for budget, groups in ((limit, [(a, b), (c,), (d,)]),
                               (limit - 1, [(a,), (b,), (c,), (d,)])):
            with self.subTest(budget=budget), patch.object(snapshot, "_BLOB_BATCH_BYTES", budget):
                with patch.object(git, "run", side_effect=respond) as run:
                    self.assertEqual(git.blobs(sizes), bodies)
                    self.assertEqual(run.call_args_list, [
                        call("cat-file", "--batch", data=b"\n".join(group) + b"\n")
                        for group in groups
                    ])

    def test_reject_bad_header_size_separator_order_and_surplus(self):
        a, b = b"a" * 64, b"b" * 64
        first, last = frame(a, b"x"), frame(b, b"y")
        git = snapshot._Git(Path("."), 10)
        for raw in (last + first, first + frame(b, b"yy"), first[:-1] + last,
                    first + last[:-1], first + last + b"\n", first + last + last):
            with self.subTest(raw=raw), patch.object(git, "run", return_value=raw):
                with self.assertRaisesRegex(ValueError, "incomplete Git blob"):
                    git.blobs({a: 1, b: 1})

    @patch.object(snapshot, "_BLOB_BATCH_BYTES", 1)
    def test_each_batch_must_end_exactly(self):
        a, b = b"a" * 40, b"b" * 40
        git = snapshot._Git(Path("."), 10)
        with patch.object(git, "run", return_value=frame(a, b"x") + frame(b, b"y")) as run:
            with self.assertRaisesRegex(ValueError, "incomplete Git blob"):
                git.blobs({a: 1, b: 1})
            run.assert_called_once_with("cat-file", "--batch", data=a + b"\n")

    @patch.object(snapshot, "_BLOB_BATCH_BYTES", 1)
    def test_second_batch_has_no_fresh_timeout(self):
        a, b = b"a" * 40, b"b" * 40
        with patch.object(snapshot, "monotonic", side_effect=[0, 1, 10]):
            git = snapshot._Git(Path("."), 10)
            with patch.object(snapshot.subprocess, "run", return_value=SimpleNamespace(stdout=frame(a, b"x"))) as run:
                with self.assertRaisesRegex(ValueError, "Git snapshot timed out"):
                    git.blobs({a: 1, b: 1})
                run.assert_called_once()
                self.assertEqual(run.call_args.kwargs["timeout"], 9)
