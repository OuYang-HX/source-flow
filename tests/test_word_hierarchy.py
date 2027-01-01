"""Lexical reduction, explicit acceptance conditions and review integrity."""
from copy import deepcopy
import json
from unittest import TestCase

from jstring.decision_errors import Exhausted, Unsupported
from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.word_hierarchy import bind, reduce_name
from tests.test_text_acceptance import SRC, QUEUE, OPTIONS, ask, example, fact

BASE = dict(kind="hierarchy",style="slash",anchors=["relative"],maxAscents=0,form="any")


class WordHierarchy(TestCase):
    def test_relative_and_anchored_names(self):
        for value, expected in [
                ("", ("relative",0,".")),
                ("museum/.././room//", ("relative",0,"room")),
                ("../cabin/../../sky", ("relative",2,"../../sky")),
                ("////cabin/../../sky", ("root",1,"/sky")),
                ("ink/.../.ochre", ("relative",0,"ink/.../.ochre")),
                ("e\u0301/é", ("relative",0,"e\u0301/é")),
                ("d:canvas", ("relative",0,"d:canvas"))]:
            self.assertEqual(reduce_name(value,"slash"), expected)

    def test_second_separator_and_roots(self):
        for value, expected in [
                (r"M:summer\sun", ("volume",0,"M:summer/sun")),
                (r"M:/mist\..\cloud", ("volume-root",0,"M:/cloud")),
                ("é:sky", ("relative",0,"é:sky")),
                (r"\orchid\..\..", ("root",1,"/")),
                (r"\\pond\petal", ("double-root",0,"//pond/petal")),
                ("////", ("double-root",0,"//"))]:
            self.assertEqual(reduce_name(value,"portable"), expected)

    def test_dispute_and_private_text(self):
        first = dict(BASE,maxAscents=1)
        p = example(src=SRC.replace("Ochre","../bluebird").replace("dusk","leaf/../lilac"),
                    actual=first,expected=BASE,relation="excess")
        f = fact(p)
        self.assertEqual((f["actualRows"],f["expectedRows"],f["disputed"]),([0,1],[0],[1]))
        self.assertTrue(select(p,QUEUE)[0])
        for output in (json.dumps(p),context_json(p,queue=QUEUE).decode()):
            for token in ("bluebird","lilac"):
                self.assertNotIn(token,output)
        self.assertEqual(f["hierarchies"],dict(actual=first,expected=BASE))

    def test_hypotheses_required_for_defer(self):
        encoded = dict(kind="rewrite", test=BASE,
                       steps=[dict(op="replace",old="~",new="/",scope="all")])
        p = example(actual=encoded,expected=BASE)
        self.assertFalse(select(p,QUEUE)[0])
        for field,val in (("anchors", []), ("maxAscents", True), ("form", "maybe"), ("style", ["slash"])):
            copy = deepcopy(p)
            fact(copy)["hierarchies"]["actual"][field] = val
            self.assertTrue(select(copy,QUEUE)[0])
        for key in ("hierarchies","rewrites"):
            copy = deepcopy(p)
            del fact(copy)[key]
            self.assertTrue(select(copy,QUEUE)[0])
        pure = example(actual=BASE,expected=BASE)
        self.assertFalse(select(pure,QUEUE)[0])
        fact(pure)["hierarchies"].pop("expected")
        self.assertTrue(select(pure,QUEUE)[0])

    def test_validated_boundaries_and_isolation(self):
        for change in (dict(maxAscents=True),dict(maxAscents=33),dict(style="unknown"),dict(form=None),
                       dict(anchors=["volume"]),dict(anchors=["root","root"]),dict(anchors=[{}]),dict(extra=1)):
            self.assertEqual(ask(dict(OPTIONS,actual=dict(BASE,**change))).reason.value,"invalid_input")
        rule = deepcopy(BASE)
        saved,accept,_ = bind(rule)
        rule["anchors"].append("root")
        self.assertNotIn("root",saved["anchors"])
        saved["anchors"].append("root")
        self.assertFalse(accept("/water"))
        self.assertTrue(accept("a"*4096))
        with self.assertRaises(Exhausted):
            accept("a"*4097)
        with self.assertRaises(Unsupported):
            accept("a\x00b")
