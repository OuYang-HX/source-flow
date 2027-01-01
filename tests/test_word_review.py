"""Same three Java calls before and after an edit to the enclosing condition."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from examples import word_review as demo
from jstring.review_context import context_json


def rows(source):
    def point(text):
        a = source.index(text)
        return dict(text=text.decode(),range=dict(byteOffset=dict(start=a,end=a+len(text))))
    return [dict(point(b"caption("+value+b")"),file=demo.FILE,ruleId="ui-caption",
                 metaVariables=dict(single=dict(TITLE=point(value))))
            for value in (b"ink + paper",b"paper + ink",b"ink.trim()")]


class WordReview(TestCase):
    def test_paired_positions(self):
        report = demo.compare(rows(demo.BEFORE),rows(demo.AFTER))
        pairs = [[item[k]["facts"]["argument_language"]["comparison"] for k in ("before","after")]
                 for item in report["items"]]
        self.assertEqual(pairs,[["absent","present"],["absent","absent"],["unknown","unknown"]])
        output = context_json(report,queue="argument-language")
        self.assertNotIn(b"blue",output)
        self.assertEqual(json.loads(output)["queue"]["retainedByReason"],{"match":1,"unknown":1})

    @skipUnless(shutil.which("git"),"Git CLI unavailable")
    def test_git_cli_and_located_captures(self):
        env = {k:v for k,v in os.environ.items() if not k.upper().startswith("GIT_")}
        env.update(PYTHONPATH=str(Path(__file__).resolve().parents[1]),PYTHONUTF8="1")
        with TemporaryDirectory() as folder:
            root = Path(folder)
            def run(*cmd):
                p = subprocess.run(cmd,capture_output=True,cwd=root,env=env,timeout=30)
                self.assertEqual(p.returncode,0,p.stderr.decode(errors="replace")[:512])
                return p.stdout
            def git(*args):
                run("git","-c","user.name=Review","-c","user.email=test@example.invalid",
                    "-c","commit.gpgsign=false","-c","core.autocrlf=false","-c","core.hooksPath=no-hooks",*args)
            git("init","-q")
            for role,data in (("before",demo.BEFORE),("after",demo.AFTER)):
                (root/demo.FILE).write_bytes(data)
                records = demo.scan(root,data) if shutil.which(os.environ.get("AST_GREP","ast-grep")) else rows(data)
                (root/(role+".ndjson")).write_bytes(b"".join(json.dumps(r).encode()+b"\n" for r in records))
                git("add",demo.FILE)
                git("commit","-qm",role)
            result = run(sys.executable,"-B","-m","jstring","review","--base","HEAD~1","--head","HEAD",
                         "--before","before.ndjson","--after","after.ndjson","--capture","TITLE",
                         "--facts","argument_language","--contract",json.dumps(demo.CONTRACT),
                         "--queue","argument-language","--format","context-pages","--",demo.FILE)
            page = json.loads(result)
            self.assertEqual(page["queue"],dict(question="argument-language",pending=3,selected=2,
                                                 deferred=1,retainedByReason=dict(match=1,unknown=1)))
            self.assertEqual(len(page["items"]),2)
