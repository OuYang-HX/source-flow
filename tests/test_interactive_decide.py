"""Observable turn-taking on a single transport with an independent cache window."""
import io
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from jstring.cli import main
from jstring.decide_cli import _request
from jstring.decisions import Reason, Request
from jstring.inspection import Inspector

FILE = "tiles.py"
DATA = "# 红蓝💎\ncolor = '青'\n".encode()
TOKEN = "'青'"
START = DATA.index(TOKEN.encode())
FIELDS = dict(file=FILE, start=START, end=START + len(TOKEN.encode()), fact="syntax", text=TOKEN)
VALID = json.dumps(FIELDS, ensure_ascii=False).encode()


class _NoCopy(bytes):
    def __getitem__(self, key):
        if isinstance(key, slice):
            raise AssertionError("copied source while checking a text field")
        return super().__getitem__(key)


class InteractiveDecisionTests(unittest.TestCase):
    def test_check_in_place_with_exact_length(self):
        sources = {os.path.abspath(FILE): _NoCopy(DATA)}
        self.assertIsInstance(_request(VALID, sources), Request)
        for text in ("", "'青", "青'", "'红'", TOKEN + " "):
            with self.subTest(text=text):
                decision = _request(json.dumps(dict(FIELDS, text=text)).encode(), sources)
                self.assertEqual(decision.reason, Reason.INVALID_INPUT)
                self.assertIn("differs", decision.diagnostics[0])

    def test_large_unrelated_range(self):
        sources = {os.path.abspath(FILE): _NoCopy(DATA + b" " * (2 * 1024 * 1024))}
        row = dict(FIELDS, end=2 * 1024 * 1024)
        self.assertEqual(_request(json.dumps(row).encode(), sources).reason, Reason.INVALID_INPUT)

    def test_reply_precedes_next_read(self):
        replies, views = [], []
        original = Inspector.decide_many

        class Writer(io.BytesIO):
            def flush(self):
                if self.tell():
                    replies.append(json.loads(self.getvalue()))
                    self.seek(0)
                    self.truncate()

        class Reader:
            def __init__(self):
                self.i = 0

            def readline(self, size):
                if len(replies) != self.i:
                    raise AssertionError("waited for next input before flushing the reply")
                line = [VALID, b"{", VALID, VALID, None][self.i]
                self.i += 1
                return line + b"\r\n" if line is not None else b""

        def observe(view, requests):
            self.assertEqual(len(requests), 1)
            views.append(view)
            return original(view, requests)

        with (patch.object(sys, "stdin", Reader()), patch.object(sys, "stdout", Writer()),
              patch.object(Path, "read_bytes", return_value=DATA),
              patch.object(Inspector, "decide_many", observe)):
            self.assertEqual(main(["decide", FILE, "--interactive", "--window", "3"]), 0)
        self.assertEqual([r["line"] for r in replies], [1, 2, 3, 4])
        self.assertEqual([r["decision"]["reason"] for r in replies],
                         ["solved", "invalid_input", "solved", "solved"])
        self.assertIs(views[0], views[1])
        self.assertIsNot(views[1], views[2])
        self.assertIs(views[1].evaluator, views[2].evaluator)

    def test_stream_write_error_stops_processing(self):
        class Broken(io.BytesIO):
            def flush(self):
                if self.tell():
                    self.seek(0)
                    raise BrokenPipeError("recipient stopped reading")
        with (patch.object(sys, "stdin", io.BytesIO(VALID + b"\n" + VALID + b"\n")),
              patch.object(sys, "stdout", Broken()), patch.object(Path, "read_bytes", return_value=DATA)):
            with self.assertRaisesRegex(BrokenPipeError, "recipient"):
                main(["decide", FILE, "--interactive"])
