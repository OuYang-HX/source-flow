"""A complete two-rule stream, with a live scanner when it is available."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
from unittest import TestCase

from examples import planned_review as demo
from jstring.review_plan import context_json,context_pages
from tests.test_word_review import rows


def saved(source):
    call = b"draw(key, text)"
    a = source.index(call)
    point = dict(text=call.decode(),range=dict(byteOffset=dict(start=a,end=a+len(call))))
    return rows(source)+[dict(point,file=demo.words.FILE,ruleId="draw-row")]


class Example(TestCase):
    def test_rules_apply_different_questions_in_one_pass(self):
        reference = demo.compare(saved(demo.BEFORE),saved(demo.AFTER))
        data = json.loads(context_json(reference))
        self.assertEqual(data["records"],8)
        self.assertEqual([g["context"]["queue"]["selected"] for g in data["groups"]],[2,1])
        row = reference["groups"][1]["report"]["items"][0]
        self.assertEqual([row[s]["facts"]["argument_transfer"]["comparison"] for s in ("before","after")],
                         ["absent","present"])
        self.assertEqual(len(list(context_pages(reference))),2)
        if shutil.which(os.environ.get("AST_GREP","ast-grep")):
            with TemporaryDirectory() as folder:
                root = Path(folder)
                pair = [demo.scan(root,src) for src in (demo.BEFORE,demo.AFTER)]
                self.assertEqual(context_json(demo.compare(*pair)),context_json(reference))
