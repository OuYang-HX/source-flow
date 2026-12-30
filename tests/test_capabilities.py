"""Discovery stays independent of source data and grammar loading."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import unittest
from unittest.mock import patch

from jstring.cli import main
from jstring.decision_errors import Reason
from jstring.decisions import _REQUIRED
from jstring.inspection import DEFAULT_FACTS, FACTS, STRUCTURAL, select_facts
from jstring.review_contract import _FIELDS, validate


class CapabilitiesTests(unittest.TestCase):
    def output(self, *args):
        stream = StringIO()
        with (redirect_stdout(stream), patch("jstring.cli.Evaluator", side_effect=AssertionError),
              patch("pathlib.Path.read_bytes", side_effect=AssertionError),
              patch("jstring.languages.import_module", side_effect=AssertionError)):
            self.assertEqual(main(["capabilities", *args]), 0)
        self.assertEqual(len(stream.getvalue().splitlines()), 1)
        return stream.getvalue()

    def test_catalog(self):
        raw = self.output()
        self.assertEqual(raw, self.output())
        data = json.loads(raw)
        self.assertEqual(data["facts"], list(FACTS))
        self.assertEqual(data["defaults"], dict(inspect=list(DEFAULT_FACTS),
                                                reviewUnits=list(STRUCTURAL), reviewRecords=[]))
        for bundle in ("all", "full"):
            self.assertEqual(data["bundles"][bundle], list(select_facts(bundle)))
        self.assertEqual(data["decide"]["reasons"], [r.value for r in Reason])
        self.assertEqual(set(data["decide"]["requiresContract"]), _REQUIRED)

    def test_examples_bind_without_sources(self):
        contracts = json.loads(self.output())["reviewContracts"]
        self.assertEqual(contracts.keys(), _FIELDS.keys())
        for name, spec in contracts.items():
            self.assertEqual(spec["fields"], sorted(_FIELDS[name]))
            self.assertEqual(set().union(*spec["examples"]), _FIELDS[name])
            for option in spec["examples"]:
                self.assertEqual(validate((name,), option), option)

    def test_filter(self):
        data = json.loads(self.output("--fact", "truth"))
        self.assertEqual(data["facts"], ["truth"])
        self.assertEqual(data["bundles"], {"all": [], "full": ["truth"]})
        self.assertEqual(list(data["reviewContracts"]), ["truth"])
        data = json.loads(self.output("--fact", "syntax"))
        self.assertEqual(data["defaults"]["reviewUnits"], ["syntax"])
        self.assertEqual(data["reviewContracts"], {})

    def test_bad_name(self):
        for name in ("", "all", "full", "syntax,value", "missing"):
            out = StringIO()
            with redirect_stdout(out), redirect_stderr(StringIO()), self.assertRaises(SystemExit) as error:
                main(["capabilities", "--fact", name])
            self.assertEqual(error.exception.code, 2)
            self.assertEqual(out.getvalue(), "")
