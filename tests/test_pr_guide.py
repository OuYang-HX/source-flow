"""Exercise the guide using the documented bytes, including an actual Git pair."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase


ROOT = Path(__file__).resolve().parents[1]


def _match(source):
    pos = source.index(b"return mark")
    def span(start):
        return dict(text=source[start:pos+11].decode(), range=dict(byteOffset=dict(start=start, end=pos+11)))
    return dict(span(pos), file="draw.py", language="Python", ruleId="paint",
                metaVariables=dict(single=dict(X=span(pos+7))))


class PRGuide(TestCase):
    def test_actual_snippet_and_commits(self):
        markdown = (ROOT / "docs" / "pr-guide.zh.md").read_text(encoding="utf-8")
        head = markdown.split("```python\n")[1].split("```")[0].encode()
        expected = json.loads(markdown.split("```json\n")[1].split("```")[0])
        self.assertEqual(_match(head), expected)
        temporary = self.enterContext(TemporaryDirectory())
        work = Path(temporary)
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        env.update(PYTHONUTF8="1", PYTHONPATH=str(ROOT))

        def run(*args, data=b""):
            return subprocess.check_output(args, input=data, env=env, cwd=work, timeout=30)

        git = ("git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
               "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", "-c", "core.hooksPath=no-hooks")
        run(*git, "init", "--quiet")
        for label, src in (("before", head.replace(b"8+x", b"8")), ("after", head)):
            (work / "draw.py").write_bytes(src)
            (work / (label + ".ndjson")).write_bytes((json.dumps(_match(src))+"\n").encode())
            run(*git, "add", "--", "draw.py")
            run(*git, "commit", "-qm", label)

        cli = (sys.executable, "-B", "-m", "jstring")
        opt = ("--contract", '{"boundary":"function"}')
        first = json.loads(run(*cli, "decide", "draw.py", "--ast-grep", "argument_sources",
                              "--capture", "X", *opt, data=(work / "after.ndjson").read_bytes()))
        self.assertEqual(first["decision"]["reason"], "solved")
        graph = first["decision"]["answer"]["facts"]["argument_sources"]
        self.assertEqual(graph["comparison"], "parameter-component")
        self.assertEqual({n["kind"] for n in graph["nodes"] if "edges" not in n},
                         {"literal", "parameter"})
        page = json.loads(run(*cli, "review", "--base", "HEAD~1", "--head", "HEAD",
                            "--before", "before.ndjson", "--after", "after.ndjson",
                            "--capture", "X", "--facts", "argument_sources", *opt,
                            "--format", "context-pages", "--", "draw.py"))
        item, = page["items"]
        for side, value in (("before", "literal-only"), ("after", "parameter-component")):
            fact = item[side]["facts"]["argument_sources"]
            self.assertEqual(fact["comparison"], value)
            self.assertTrue(fact["conditional"])
