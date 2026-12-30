"""Snapshot indexes are independent and optional CLI formatting is single-use."""
import io
import json
from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import patch

from jstring import Decision, Evaluator, Inspector, Request
from jstring import languages
from jstring.cli import main
from jstring.review import review


class LazyRegistryTests(TestCase):
    def test_default_units_do_not_construct_value_groups(self):
        sources = {"a.py": b"def draw(): return 12\n", "b.js": b"function line(){return 3;}"}
        with patch.object(languages, "Project", side_effect=AssertionError):
            result = review(sources, sources)
            self.assertEqual(result["summary"]["total"], 2)
            view = Evaluator({"A.java": 'class A {String x = "blue";}'})
            self.assertEqual(view.at("A.java", 20, 26).values, ("blue",))

    def test_value_group_belongs_to_one_snapshot(self):
        old = {"panel.py": b'import ink\ncaption(ink.LABEL)\n', "ink.py": b'LABEL = "sea"\n'}
        start = old["panel.py"].index(b"ink.LABEL")
        point = ("panel.py", start, start + 9)
        with patch.object(languages, "Project", wraps=languages.Project) as created:
            x = Evaluator(old)
            y = x.updated(dict(old, **{"ink.py": b'LABEL = "sky"\n'}))
            self.assertEqual(created.call_count, 0)
            self.assertEqual(x.at(*point).values, ("sea",))
            self.assertEqual(y.at(*point).values, ("sky",))
            self.assertEqual(x.at(*point).values, ("sea",))
            self.assertEqual(created.call_count, 2)

    def test_cli_owns_answers_and_public_copies_remain_independent(self):
        name, raw = "draw.py", b"def draw(x): return x + 7\n"
        start = raw.rindex(b"x")
        req = Request(name, start, start + 1, "argument_sources", {"boundary": "function"})
        original = Inspector({name: raw}).decide(req)
        saved = original.to_dict()
        saved["answer"]["facts"].clear()
        expected = original.to_dict()
        self.assertIn("argument_sources", expected["answer"]["facts"])
        source = json.dumps(vars_dict(req))+"\n"
        stream = io.StringIO()
        with (patch.object(sys, "stdin", io.StringIO(source * 3)), patch.object(sys, "stdout", stream),
              patch.object(Path, "read_bytes", return_value=raw),
              patch.object(Decision, "to_dict", side_effect=AssertionError)):
            self.assertEqual(main(["decide", name]), 0)
        self.assertEqual([json.loads(s)["decision"] for s in stream.getvalue().splitlines()], [expected] * 3)


def vars_dict(req):
    return {key: getattr(req, key) for key in ("file", "start", "end", "fact", "contract")}
