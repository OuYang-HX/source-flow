"""Uniform text over caller groups in an inert two-revision review."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from jstring import review_cli
from jstring.git_snapshot import GitPair
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_review_contract import record


FACT = "argument_sources"
CONTRACT = dict(selection="argument", boundary="snapshot", returns="text",
                resolution="direct-names", callerIndex="by-name")
FILE = "Gallery.py"
TARGET = "part + rest"
QUEUE = "text-change"
BASE = """def paint(part, rest):
    draw(part + rest)
def north(): paint("aqua", "relle")
def south(): paint("aquare", "lle")
"""
EQUAL = BASE.split("def south")[0].replace('"aqua", "relle"', '"", "aquarelle"')
OTHER = EQUAL.replace("aquarelle","moonlight")


def pair(left, right, target=TARGET, **options):
    opts = dict(contract=CONTRACT,align_text_origins=True)
    opts.update(options)
    return review({FILE:left.encode()},{FILE:right.encode()},[record(FILE,right,target)],
                  before_records=[record(FILE,left,target)],facts=FACT,captures="X",**opts)


class PairedTextOrigins(TestCase):
    def ask(self, report, answer):
        item, = report["items"]
        expected = answer != "equal"
        self.assertTrue(item["needsReview"])
        self.assertEqual(item["textDelta"]["comparison"], answer)
        saved = deepcopy(report)
        selected, counts = select(report, QUEUE)
        self.assertEqual(selected, [item] if expected else [])
        page = json.loads(context_json(report,queue=QUEUE))
        self.assertEqual(page["queue"],counts)
        self.assertEqual(page["textAlignment"],"origins")
        self.assertEqual(page["summary"],report["summary"])
        self.assertEqual(bool(page["items"]), expected)
        self.assertEqual(report,saved)
        return item["textDelta"]

    def test_paired_splits_without_cross_product(self):
        result = self.ask(pair(BASE,EQUAL), "equal")
        self.assertEqual((result["beforeCases"],result["afterCases"]),(2,1))
        report = pair(BASE,OTHER)
        self.ask(report,"changed")
        for token in ("aqua","relle","moonlight"):
            self.assertNotIn(token,json.dumps(report))
            self.assertNotIn(token,context_json(report,queue=QUEUE).decode())
        self.assertNotIn("textDelta",pair(BASE,OTHER,align_text_origins=False)["items"][0])

    def test_open_or_several_results_are_retained(self):
        for before in (BASE.split("def north")[0],BASE.replace("relle","rille",1),
                       BASE.replace('"aqua"','"aqua!"',1), '# coding: latin-1\n' + BASE):
            with self.subTest(before=before):
                self.ask(pair(before,EQUAL),"unknown")

    def test_multiple_definitions_and_non_ascii(self):
        left = '''def paint(day):
    if day:
        word = "色" + "紙"
    else:
        word = "色紙"
    draw(word)
'''
        right = left.replace('"色" + "紙"',"'色紙'")
        self.ask(pair(left,right,"word"),"equal")
        self.ask(pair(left,right.replace("色紙","畫紙"),"word"),"changed")
        self.ask(pair(left,right.replace("色紙","畫紙",1),"word"),"unknown")

    def test_failures_and_limits_do_not_drop_a_row(self):
        with patch("jstring.review_origin_delta._MAX_RESULT",4):
            result = self.ask(pair(BASE,EQUAL),"unknown")
            self.assertEqual(result["status"],"exhausted")
        for change in ("case","evidence","caller","literal","kind","truncated","status"):
            p = pair(BASE,EQUAL)
            i = p["items"][0]
            graph = i["after"]["facts"][FACT]
            if change == "case":
                i["textDelta"]["afterCases"] = True
            elif change == "evidence":
                graph["nodes"][0]["edges"] = []
            elif change == "caller":
                graph["invocations"] = 0
            elif change == "literal":
                next(n for n in graph["nodes"] if n["kind"]=="literal")["literalKind"] = "integer"
            elif change == "kind":
                graph["returns"] = "locals"
            elif change == "status":
                i["textDelta"]["status"] = "unsupported"
            else:
                p["truncated"] = True
            self.assertEqual(select(p,QUEUE)[0],p["items"],change)

    def test_requires_paired_text_arguments(self):
        with self.assertRaises(TypeError):
            pair(BASE,EQUAL,align_text_origins=1)
        for changes in (dict(align_text_parameters=True),dict(contract=dict(CONTRACT,returns="locals")),
                        dict(contract=None),dict(align_boolean_inputs=True)):
            with self.assertRaises(ValueError):
                pair(BASE,EQUAL,**changes)
        with self.assertRaises(ValueError):
            review(None,{FILE:BASE.encode()},[record(FILE,BASE,TARGET)],facts=FACT,
                   contract=CONTRACT,captures="X",align_text_origins=True)

    def test_cli_uses_ordinary_queue(self):
        parser = argparse.ArgumentParser()
        review_cli.add_review(parser.add_subparsers())
        sides = GitPair("1"*40,"2"*40,{FILE:BASE.encode()},{FILE:EQUAL.encode()})
        with TemporaryDirectory() as tmp:
            left, right = Path(tmp)/"left", Path(tmp)/"right"
            for file, data in ((left,BASE),(right,EQUAL)):
                file.write_text(json.dumps(record(FILE,data,TARGET)),encoding="utf-8")
            args = parser.parse_args(["review","--base","1"*40,"--before",str(left),"--after",str(right),
                                      "--capture","X","--facts",FACT,"--contract",json.dumps(CONTRACT),
                                      "--align-text-origins","--format","context-pages","--queue",QUEUE,"--",FILE])
            with patch("jstring.git_snapshot.read_pair",return_value=sides), patch(
                    "jstring.review_cli._write_output") as emit:
                args.run(args)
            page = json.loads(emit.call_args.args[0])
            self.assertEqual(page["queue"]["deferred"],1)
            self.assertFalse(page["items"])
