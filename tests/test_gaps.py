"""Offline checks of the long-form teaching evidence ledger."""
from collections import Counter
from contextlib import redirect_stdout
import csv
import io
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from evaluation.quality import catalog, gaps


class GapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cells, cls.totals = gaps.assemble()
        cls.index = {(c["cwe"], c["language"]): c for c in cls.cells}

    def test_full_matrix(self):
        rows, facts = catalog.assemble()
        self.assertEqual(len(self.cells), 957 * 11)
        self.assertEqual(self.totals, catalog.summarize(rows))
        self.assertEqual({k: c["status"] for k, c in self.index.items()},
                         {(r["cwe"], lang): r[lang] for r in rows for lang in catalog.GRAMMARS})
        for key, c in self.index.items():
            self.assertEqual(bool(c["review"]), c["status"] == "open")
            self.assertEqual(bool(c["evidence"]), c["status"] != "open")
            self.assertIn(c["abstraction"], {"Pillar", "Variant", "Class", "Base", "Compound"})
            if key in facts:
                self.assertTrue(facts[key].items() <= c["evidence"].items())
                self.assertTrue(c["evidence"]["firstTable"])
        for lang, expected in self.totals["perGrammar"].items():
            self.assertEqual(Counter(c["status"] for c in gaps.select(self.cells, language=lang)), expected)

    def test_independent_flags_and_evidence(self):
        pair = self.index[129, "cpp"]
        self.assertEqual((pair["explicitlyNamed"], pair["languageIndependent"]), (1, 1))
        self.assertEqual(pair["evidence"]["rules"][0]["language"], "cpp")
        self.assertTrue(self.index[129, "sql"]["evidence"]["reason"])
        self.assertTrue(self.index[129, "java"]["evidence"]["rules"])
        self.assertEqual(self.index[617, "java"]["evidence"]["model"], "assertions enabled")
        self.assertEqual(len(self.index[834, "java"]["evidence"]["supplemental"]), 1)
        self.assertEqual(self.index[5, "java"]["status"], "open")
        self.assertEqual(self.index[5, "java"]["explicitlyNamed"], 1)

    def test_selection(self):
        with self.assertRaises(ValueError):
            gaps.select(self.cells, -1)
        selected = gaps.select(self.cells, language="java", open_only=True)
        report = gaps.summary(selected, self.totals)
        self.assertEqual(report["cells"], {"open": self.totals["perGrammar"]["java"]["open"]})
        self.assertEqual(sum(report["openByReview"].values()), len(selected))
        self.assertEqual(report["fullCatalog"]["cells"], self.totals["cells"])

    def test_cli(self):
        def run(*args):
            with patch.object(gaps, "assemble", return_value=(self.cells, self.totals)), redirect_stdout(io.StringIO()) as out:
                gaps.main(args)
                return out.getvalue()

        data = list(csv.DictReader(io.StringIO(run("CWE-129", "--language", "sql", "--csv"))))
        self.assertEqual(len(data), 1)
        self.assertEqual(json.loads(data[0]["evidence"]), self.index[129, "sql"]["evidence"])
        self.assertEqual(json.loads(run("129", "--open-only"))["details"], [])
        self.assertEqual(len(run("129", "--open-only", "--csv").splitlines()), 1)

    def test_zip_rejects_wrong_ids(self):
        with self.assertRaisesRegex(ValueError, "catalog IDs"):
            gaps._abstractions(Path("unused.zip"), {5: {"coverage": "open"}})

    def test_offline_level_and_mapping_counts(self):
        data = gaps.summary(self.cells, self.totals)
        self.assertEqual(data["selectedNumbers"], 957)
        self.assertEqual(data["numberMappingUsage"],
                         {"Allowed": 755, "Allowed-with-Review": 101, "Discouraged": 44, "Prohibited": 57})
        self.assertEqual(data["numberAbstraction"],
                         {"Base": 519, "Variant": 293, "Class": 128, "Pillar": 10, "Compound": 7})
        self.assertEqual(self.index[1103, "java"]["mappingUsage"], "Prohibited")
        with patch.object(gaps, "LEVELS_SHA", "0" * 64), self.assertRaisesRegex(ValueError, "CWE metadata"):
            gaps._abstractions(None, {})

    @unittest.skipUnless(os.environ.get("CWE_CATALOG_ZIP"), "optional pinned CWE ZIP")
    def test_optional_zip(self):
        cells, totals = gaps.assemble(Path(os.environ["CWE_CATALOG_ZIP"]))
        self.assertEqual(totals, self.totals)
        self.assertTrue(all(c["abstraction"] for c in cells))
        self.assertEqual(cells, self.cells)
