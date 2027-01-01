"""Read only inert Java texts from a temporary, local Git commit."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

from tests.test_review_results import FACT, FILE, QUESTION, SPEC, match, source


class ReturnQuestionCLI(TestCase):
    def test_support_is_explicit(self):
        repo = Path(self.enterContext(TemporaryDirectory()))
        env = {k:v for k,v in os.environ.items() if not k.upper().startswith("GIT_")}
        env.update(PYTHONUTF8="1", PYTHONPATH=str(Path(__file__).resolve().parents[1]))
        def invoke(*args, data=None):
            return subprocess.run(args, input=data, cwd=repo, env=env, capture_output=True, timeout=30)
        for path,contents in source().items():
            (repo/path).write_bytes(contents)
        for args in (("init","-q"), ("add",FILE,"Brush.java"), ("commit","-qm","First")):
            invoke("git","-c","user.name=Test","-c","user.email=review@example.invalid",
                   "-c","commit.gpgsign=false",*args).check_returncode()
        for group, support, expected in (("snapshot-results",[],1),("snapshot-results",["Brush.java"],0),
                                         ("calls",["Brush.java"],None)):
            result = invoke(sys.executable,"-B","-m","jstring","review","--match","--facts",FACT,
                            "--contract",json.dumps(dict(SPEC,group=group)),"--format","context",
                            "--queue",QUESTION,"--",FILE,*support,data=(json.dumps(match())+"\n").encode())
            if expected is None:
                self.assertEqual(result.returncode, 2)
                self.assertFalse(result.stdout)
                self.assertIn(b"snapshot-results",result.stderr)
            else:
                self.assertEqual(result.returncode,0,result.stderr)
                self.assertEqual(json.loads(result.stdout)["queue"]["selected"],expected)
                self.assertNotIn(b"brush.mark",result.stdout)
