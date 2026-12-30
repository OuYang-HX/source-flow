"""Exercise the CLI output boundary without reading a repository."""
import argparse
import io
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from jstring import review_cli
from jstring.review_context import context_pages


def sample():
    row = dict(file="例.py", ruleId="demo", capture="X", status="added",
               reasons=["line\nbreak"], needsReview=True)
    return dict(base=None, head="demo", summary={"needsReview": 4}, sourceErrors=[],
                mappingLimited=[], items=[dict(row, file=f"{i}例.py") for i in range(4)])


def emit(report, stdout, *, spool=True):
    parser = argparse.ArgumentParser()
    review_cli.add_review(parser.add_subparsers())
    args = parser.parse_args(["review", "--units", "--format", "context-pages",
                              "--context-bytes", "300",
                              *(["--spool-pages"] if spool else []), "例.py"])
    pair = SimpleNamespace(after={}, base_id=None, head_id="demo")
    with patch("jstring.git_snapshot.read_pair", return_value=pair), \
            patch("jstring.review.review", return_value=report), \
            patch("sys.stdout", stdout):
        return args.run(args)


class PageOutputTests(unittest.TestCase):
    def test_spool_requires_pages_before_git(self):
        parser = argparse.ArgumentParser()
        review_cli.add_review(parser.add_subparsers())
        for mode in ("context", "report"):
            args = parser.parse_args(["review", "--units", "--format", mode,
                                      "--spool-pages", "例.py"])
            with patch("jstring.git_snapshot.read_pair", side_effect=AssertionError("Git read")), \
                    self.assertRaisesRegex(ValueError, "requires --format context-pages"):
                args.run(args)

    def test_default_never_spools_and_writes_individual_pages(self):
        report = sample()
        pages = list(context_pages(report, max_bytes=300))
        self.assertGreater(len(pages), 1)
        chunks = []
        out = SimpleNamespace(buffer=SimpleNamespace(write=chunks.append))
        with patch("tempfile.SpooledTemporaryFile", side_effect=AssertionError("unexpected buffer")):
            self.assertEqual(emit(report, out, spool=False), 0)
        self.assertEqual(chunks, pages)

    def test_one_page_does_not_construct_a_spool(self):
        report = sample()
        report["items"].clear()
        report["summary"]["needsReview"] = 0
        expected, = context_pages(report, max_bytes=300)
        out = io.BytesIO()
        with patch("tempfile.SpooledTemporaryFile", side_effect=AssertionError("unexpected buffer")):
            emit(report, SimpleNamespace(buffer=out))
        self.assertEqual(out.getvalue(), expected)

    def test_invalid_second_page_does_not_emit_first(self):
        def source():
            yield b"first\n"
            raise ValueError("incomplete page")
        out = io.BytesIO()
        with patch("sys.stdout", SimpleNamespace(buffer=out)), self.assertRaisesRegex(ValueError, "incomplete page"):
            review_cli._write_pages(source())
        self.assertEqual(out.getvalue(), b"")

    def test_binary_and_text_after_rollover(self):
        report = sample()
        pages = list(context_pages(report, max_bytes=300))
        self.assertGreater(len(pages), 1)
        for binary in (True, False):
            stream = io.BytesIO() if binary else io.StringIO()
            out = SimpleNamespace(buffer=stream) if binary else stream
            spool = tempfile.SpooledTemporaryFile(max_size=1)
            with spool, patch("tempfile.SpooledTemporaryFile", return_value=spool):
                self.assertEqual(emit(report, out), 0)
                self.assertTrue(spool.closed)
            expected = b"".join(pages)
            self.assertEqual(stream.getvalue(), expected if binary else expected.decode())

    def test_invalid_last_item_emits_nothing(self):
        for reason, message in [("x" * 300, "context byte limit too small for a review item"),
                                (float("nan"), "Out of range float")]:
            report = sample()
            report["items"][-1]["reasons"] = [reason]
            for spool in (False, True):
                out = io.StringIO()
                with self.assertRaisesRegex(ValueError, message):
                    emit(report, out, spool=spool)
                self.assertEqual(out.getvalue(), "")

    def test_spill_failure_emits_nothing(self):
        out = io.StringIO()
        with patch("tempfile.SpooledTemporaryFile", return_value=tempfile.SpooledTemporaryFile(1)), \
                patch("tempfile.TemporaryFile", side_effect=OSError("disk full")), \
                self.assertRaisesRegex(OSError, "disk full"):
            emit(sample(), out)
        self.assertEqual(out.getvalue(), "")

    def test_small_result_never_writes_a_joined_buffer(self):
        report = sample()
        chunks = []
        out = SimpleNamespace(buffer=SimpleNamespace(write=chunks.append))
        with patch("tempfile.TemporaryFile", side_effect=AssertionError("unexpected spill")):
            emit(report, out)
        self.assertEqual(chunks, list(context_pages(report, max_bytes=300)))
