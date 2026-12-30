"""Source-only SQLite drawing exercises."""
import unittest

from jstring import Inspector
from jstring.storage_values import describe


class StorageValuesTests(unittest.TestCase):
    contract = dict(table="dots", write="sqlite-ordinary-insert",
                    columns=dict(x="INTEGER", paint="TEXT"))

    def query(self, text, token, **opts):
        file = "drawing.sql"
        start = len(text[:text.index(token)].encode())
        node = Inspector({file: text}).evaluator.exact_node(file, start, start+len(token.encode()))
        return describe(file, node, opts.get("lang", "sql"), opts.get("contract", self.contract))

    def test_reordered_bytes(self):
        src = "INSERT INTO dots(paint,x)\nVALUES ('海蓝','002');"
        result = self.query(src, "'002'")
        self.assertEqual((result["column"], result["ordinal"], result["inputClass"],
                          result["storageClass"]), ("x", 2, "TEXT", "INTEGER"))
        for step, target in zip(result["evidence"], ["dots", "x", "'002'"], strict=True):
            span = step["byteOffset"]
            self.assertEqual(src.encode()[span["start"]:span["end"]], target.encode())

    def test_equal_span_and_nested_number(self):
        src = "INSERT INTO dots(x,paint) VALUES (NULL,-7);"
        self.assertEqual(self.query(src, "NULL")["storageClass"], "NULL")
        self.assertEqual(self.query(src, "-7")["storageClass"], "TEXT")
        self.assertFalse(self.query(src, "7")["complete"])

    def test_contract(self):
        src = "INSERT INTO dots(x,paint) VALUES (9,'red');"
        for contract in (None, {}, dict(self.contract, table="paths"),
                         dict(self.contract, columns={"x": "INTEGER", "X": "TEXT"}),
                         dict(self.contract, strict=True)):
            self.assertFalse(self.query(src, "9", contract=contract)["complete"])
        self.assertFalse(self.query(src, "9", lang="java")["complete"])

    def test_budgets_and_extra_syntax(self):
        src = "INSERT INTO dots(x,paint) VALUES (8,'green');"
        for text in (src + src, src.replace("green", "y"*256),
                     src.replace(" VALUES", " "*8192+"VALUES"),
                     src.replace("dots", "main.dots"), src.replace("8,", "8+1,")):
            self.assertFalse(self.query(text, "8")["complete"])
