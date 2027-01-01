import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from jstring import review_cli
from jstring.git_snapshot import GitPair
from tests.test_observation_change import _args, _drawing


class ObservationChangeCLI(TestCase):
    def call(self, model, *, align=True, queue="observation-change"):
        parser = argparse.ArgumentParser()
        review_cli.add_review(parser.add_subparsers())
        data = _args(_drawing("ochre"),_drawing("ivory"),model)
        pair = GitPair("1"*40, "2"*40, data["before"],data["after"])
        with TemporaryDirectory() as t:
            paths = [Path(t)/name for name in ("before_records","after_records")]
            for path in paths:
                path.write_text(json.dumps(data[path.name]), encoding="utf-8")
            args = parser.parse_args([
                "review", "--base","1"*40, "--before",str(paths[0]),"--after",str(paths[1]),
                "--capture","X","--facts","input_influence","--contract",json.dumps(data["contract"]),
                "--format","context-pages","--queue",queue, *(["--align-observations"] if align else []),
                "--","studio.py"])
            with patch("jstring.git_snapshot.read_pair",return_value=pair), patch(
                    "jstring.review_cli._write_output") as output:
                args.run(args)
            return json.loads(output.call_args.args[0])

    def test_parser_and_context(self):
        self.assertEqual(self.call("length")["queue"]["deferred"],1)
        report = self.call("text")
        self.assertEqual(report["queue"]["selected"],1)
        self.assertEqual(report["items"][0]["observationDelta"]["changed"],4)
        with self.assertRaises(ValueError):
            self.call("length",align=False)
        with self.assertRaises(ValueError):
            self.call("length",queue="input-influence")
