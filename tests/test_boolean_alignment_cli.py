"""CLI alignment is passed through with both raw and contextual output."""
import json
from unittest import TestCase
from unittest.mock import patch

from jstring.git_snapshot import GitPair
from tests.test_review_contract import record


class BooleanAlignmentCLI(TestCase):
    def test_cli_binds_both_sides_and_context_hides_rows(self):
        import argparse
        import tempfile
        from pathlib import Path
        from jstring import review_cli

        parser = argparse.ArgumentParser()
        review_cli.add_review(parser.add_subparsers())
        texts = ("a and b", "a or b")
        path = "dots.py"
        files = [{path: ("def draw(a, b): return " + text + "\n").encode()} for text in texts]
        pair = GitPair("1" * 40, "2" * 40, *files)
        with tempfile.TemporaryDirectory() as tmp:
            paths = [Path(tmp) / k for k in ("before", "after")]
            for part, data, text in zip(paths, files, texts, strict=True):
                part.write_text(json.dumps(record(path, data[path].decode(), text)), encoding="utf-8")
            params = ["review", "--base", "1" * 40, "--before", str(paths[0]), "--after", str(paths[1]),
                      "--capture", "X", "--align-boolean-inputs", "--pair-by-context",
                      "--facts", "boolean_outcomes", "--contract", '{"inputs":"parameters"}']
            for fmt in ("report", "context"):
                extra = ["--include-values"] if fmt == "report" else []
                args = parser.parse_args([*params, *extra, "--format", fmt, "--", path])
                with patch("jstring.git_snapshot.read_pair", return_value=pair), patch(
                        "jstring.review_cli._write_output") as emit:
                    args.run(args)
                item = json.loads(emit.call_args.args[0])["items"][0]
                self.assertEqual(item["booleanDelta"]["different"], 2)
                self.assertEqual("first" in item["booleanDelta"], fmt == "report")
