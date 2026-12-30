"""Public storage_values contract and snapshot isolation."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from jstring import Inspector
from jstring.cli import main

_FACT = "storage_values"
_SQL = "INSERT INTO Dots (Ink, X) VALUES (NULL, '042');"
_START = _SQL.index("'042'")
_SPAN = ("x.sql", _START, _START + 5)


class StorageContractTests(unittest.TestCase):
    def setUp(self):
        self.view = Inspector({"x.sql": _SQL, "x.py": "42"})
        self.contract = dict(table="dots", columns={"x": "NUMERIC", "INK": "TEXT"},
                             write="sqlite-ordinary-insert",
                             expected={"X": ["INTEGER"], "ink": ["TEXT", "NULL"]})

    def ask(self, span=_SPAN, **overrides):
        return self.view.assess(*span, fact=_FACT,
                                contract={**self.contract, **overrides})["facts"][_FACT]

    def test_compare_after_conversion_and_isolate_queries(self):
        snapshot = deepcopy(self.contract)
        ordinary = self.view.at(*_SPAN, facts=_FACT)
        self.assertFalse(ordinary["facts"][_FACT]["complete"])
        result = self.ask()
        self.assertEqual((result["column"], result["inputClass"], result["storageClass"],
                          result["comparison"]), ("x", "TEXT", "INTEGER", "within"))
        self.assertNotIn("042", json.dumps(result))
        original = deepcopy(result)
        del original["comparison"]
        result["evidence"][0].clear()
        self.assertEqual(self.contract, snapshot)
        self.contract["expected"]["X"][0] = "TEXT"
        self.assertEqual(self.ask()["comparison"], "outside")
        self.assertEqual(result["comparison"], "within")
        start = _SQL.index("NULL")
        self.assertEqual(self.ask(("x.sql", start, start + 4))["comparison"], "within")
        del self.contract["expected"]
        raw = self.ask()
        self.assertEqual(raw, original)
        self.assertTrue(raw["evidence"][0])
        self.assertNotIn("comparison", raw)
        self.assertEqual(self.view.at(*_SPAN, facts=_FACT), ordinary)

    def test_unknown(self):
        for report in (self.ask(table="other"), self.ask(("x.py", 0, 2)),
                       self.ask(("x.sql", _START + 1, _START + 2))):
            self.assertFalse(report["complete"])
            self.assertEqual(report["comparison"], "unknown")

    def test_reject_invalid_shapes_even_for_inexact_spans(self):
        for invalid in (dict(extra=True), dict(write=1), dict(write="secret"),
                        dict(table="a"*64), dict(table="é"), dict(columns=[]),
                        dict(columns={}), dict(columns={"x": "secret"}),
                        dict(columns={"X": "TEXT", "x": "TEXT"}),
                        dict(columns={f"x{i}": "INTEGER" for i in range(33)}),
                        dict(expected=None), dict(expected={"x": ["INTEGER"]}),
                        dict(expected={"x": ["TEXT"], "X": ["TEXT"]}),
                        dict(expected={"x": ["TEXT"], "other": ["TEXT"]}),
                        *(dict(expected={"x": value, "ink": ["TEXT"]}) for value in
                          ([], ["TEXT", "TEXT"], ["NUMERIC"], ["secret"], [1], [[]],
                           ["TEXT"] * 6, "TEXT", ("TEXT",)))):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError) as error:
                self.ask(("x.sql", _START + 1, _START + 2), **invalid)
            self.assertNotIn("secret", str(error.exception))

    def test_cli(self):
        args = ["inspect", "x.sql", "--start", str(_START), "--end", str(_START+5),
                "--facts", _FACT, "--contract"]
        payload = json.dumps(self.contract)
        out = io.StringIO()
        with patch.object(Path, "read_bytes", return_value=_SQL.encode()):
            with redirect_stdout(out):
                self.assertEqual(main([*args, payload]), 0)
            self.assertEqual(json.loads(out.getvalue())["facts"][_FACT], self.ask())
            for invalid in (payload.replace('"X":', '"X":["secret"],"X":'),
                            payload.replace("INTEGER", "secret")):
                err = io.StringIO()
                with redirect_stderr(err), self.assertRaises(SystemExit):
                    main([*args, invalid])
                self.assertNotIn("secret", err.getvalue())
