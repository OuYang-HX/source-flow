"""Offline tests. No inspector or source execution."""
from copy import deepcopy
import unittest
from unittest.mock import patch
from evaluation.quality import boolean_transfer as bt


class Transfer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = bt.panel()

    def test_spans(self):
        self.assertEqual(len(self.rows),453)
        for q in self.rows:
            start,end = q["byteOffset"].values()
            src = q["source"].encode()
            expr = src[start:end].decode()
            self.assertEqual(expr.strip(),expr)
            self.assertTrue(expr)
            self.assertTrue(src[:start].decode().endswith(("return ","if ","if (","SELECT ","WHERE ")))
            self.assertTrue(src[end:].decode().startswith((" FROM ",";", ":", " {", ") {", "\n")))
            self.assertEqual(expr.count("("),expr.count(")"))

    def test_truth(self):
        inputs = [dict(name=n, nullable=True) for n in "ab"]
        self.assertEqual(bt.oracle(("&","a","b"),inputs),
                         dict(complete=True,verdict="mixed",counts=dict(true=1,false=5,null=3),
                              witnesses=dict(true=[True,True], false=[False,False], null=[True,None]), essential=[0,1]))
        self.assertEqual(bt.oracle(("|","b",True),inputs)["essential"],[])
        self.assertEqual(bt.oracle(("=",None,"a"),inputs)["verdict"],"always-null")

    def test_review(self):
        rows = self.rows[:2]+self.rows[-1:]
        entries = []
        for q in rows:
            fact = dict(q["expected"],evidence=[{"role":"test"}],reasons=["test"])
            a = dict(file=q["file"], byteOffset=q["byteOffset"], facts={bt.FACT:fact})
            self.assertTrue(bt.matches(q,a))
            self.assertFalse(bt.matches(q,dict(a,file="wrong")))
            entries.append(dict(id=q["id"], replies=[a,a], after=[a,a]))
        runs = [dict(panel=bt.LOCK, engine="fixture", reverse=r, entries=deepcopy(entries[::-1] if r else entries))
                for r in (False,True)]
        with patch.object(bt,"panel",return_value=rows):
            self.assertEqual(bt.score("fixture",runs)["passed"],3)
            runs[0]["entries"][0]["replies"][1]={}
            self.assertEqual(bt.score("fixture",runs)["passed"],2)
            runs[1]["entries"].pop()
            with self.assertRaises(ValueError):
                bt.score("fixture",runs)
