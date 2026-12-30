"""Check the classroom oracle, simulated wire failures and the real CLI."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from evaluation.quality import decide_examples as examples


class ClassroomTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files, cls.rows = examples.examples()
        cls.expected, cls.transport = examples.reference(cls.files, cls.rows)

    def test_controls(self):
        examples.validate(self.expected, self.transport)
        self.assertEqual(self.rows[11:22], self.rows[25:31] + self.rows[33:])
        for raw in self.rows[:11]:
            item = json.loads(raw)
            source = self.files[item["file"]]
            self.assertGreater(item["start"], source.decode().index(item["text"]))
            self.assertEqual(source[item["start"]:item["end"]], b"17 + 6")
        self.assertEqual(self.expected[24]["decision"]["reason"], "invalid_input")
        self.assertEqual(self.expected[-1]["decision"]["reason"], "solved")

    def test_comparison(self):
        lines = list(map(examples.encode, self.expected))
        row = json.loads(lines[31])
        row["decision"]["diagnostics"] = ["text differs"]
        lines[31] = examples.encode(row)
        examples.compare("\n".join(lines), self.expected, self.transport)
        for index, replacement in ((0, lines[1]), (31, lines[0]), (32, "{}")):
            changed = lines.copy()
            changed[index] = replacement
            with self.assertRaises((ValueError, KeyError)):
                examples.compare("\n".join(changed), self.expected, self.transport)
        with self.assertRaises(ValueError):
            examples.compare("\n".join(lines[:-1]), self.expected, self.transport)

    def test_cli_matches_single_questions(self):
        root = str(Path(__file__).resolve().parents[1])
        data = ("\n".join(self.rows) + "\n").encode()
        with tempfile.TemporaryDirectory() as working:
            for name, source in self.files.items():
                (Path(working) / name).write_bytes(source)
            for window in examples.WINDOWS:
                with self.subTest(window=window):
                    output = subprocess.check_output(
                        [sys.executable, "-B", "-m", "jstring", "decide", *self.files,
                         "--window", str(window)],
                        input=data, cwd=working, env=dict(os.environ, PYTHONPATH=root), timeout=60,
                    )
                    examples.compare(output.decode(), self.expected, self.transport)

    def test_wire_and_paths(self):
        windows = []

        def replay(command, *, cwd, input, **options):
            self.assertEqual(command[1:-2], ["decide", *self.files])
            self.assertEqual(command[-2], "--window")
            windows.append(int(command[-1]))
            for name, source in self.files.items():
                self.assertEqual((Path(cwd) / name).read_bytes(), source)
            self.assertEqual(input.decode(), "\n".join(self.rows) + "\n")
            return examples.subprocess.CompletedProcess(
                command, 0, ("\n".join(map(examples.encode, self.expected)) + "\n").encode()
            )

        with patch.object(examples.subprocess, "run", side_effect=replay):
            examples.check("source-flow", self.files, self.rows, self.expected, self.transport)
        self.assertEqual(windows, [1, 32, 256])
