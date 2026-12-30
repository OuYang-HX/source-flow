"""The aggregate counts only registered classroom projections."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from evaluation.quality import atlas, atlas_catalog, atlas_cost


class AtlasTest(TestCase):
    def test_populations(self):
        self.assertEqual(len(atlas.STUDIES), len(set(atlas.STUDIES)))
        self.assertEqual(set(atlas_cost.CHOICES), set(atlas.STUDIES) - {"ivory"})
        self.assertFalse(set(atlas_cost.SHARED) & set(atlas.STUDIES))
        self.assertEqual(len(atlas_cost.SHARED), 5)
        self.assertEqual(len(atlas.STUDIES), 11)
        for name in atlas.STUDIES:
            study = atlas.probe(name)
            self.assertTrue(callable(study.legacy) and callable(study.score))
            if name in atlas_cost.CHOICES:
                self.assertTrue(callable(study.TIMER.summarize))
            if name not in atlas.CELLS:
                self.assertEqual(atlas._project(name, {}), [])
        with self.assertRaises(ValueError):
            atlas.probe("invalid")

    def test_different_control_cannot_pass(self):
        with patch.object(atlas, "probe") as mock:
            mock.return_value.legacy.return_value = {"examples": [1, 2]}
            atlas._compare("sienna", {}, atlas._hash({"examples": [1, 2]}))
            with self.assertRaisesRegex(ValueError, "changed a control"):
                atlas._compare("sienna", {}, atlas._hash({"examples": [1]}))

    def test_duplicate_keys_and_missing_prior_rejected(self):
        row = dict(cwe=1094, language="sql")
        with self.assertRaisesRegex(ValueError, "duplicate"):
            atlas._projection([row, dict(row, contract="other")])
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            atlas._save(folder / "controls.json", dict(engine=atlas.PREVIOUS, studies={}))
            with self.assertRaisesRegex(ValueError, "pre-batch population"):
                atlas._controls(folder)

    def test_locators_are_shared_by_declaration_shape_only(self):
        self.assertEqual(atlas_catalog._locator(1101, "python"), atlas_catalog._locator(1110, "python"))
        self.assertNotEqual(atlas_catalog._locator(1094, "sql"), atlas_catalog._locator(1067, "sql"))
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "rules").mkdir()
            for name, cwe in atlas.CELLS.items():
                for language in atlas.probe(name).LANGUAGES:
                    key, content = atlas_catalog._locator(cwe, language)
                    path = base / "rules" / (key + ".yml")
                    path.write_bytes(content)
                    _, rules = atlas_catalog.rules(base, cwe, language)
                    self.assertEqual(rules, [dict(id=key, yaml=content.decode())])
                    path.write_bytes(content + b"\n")
                    with self.assertRaisesRegex(ValueError, "changed classroom locator"):
                        atlas_catalog.rules(base, cwe, language)

    def test_only_held_sql_rows_are_projected(self):
        for name, key, positives, negatives in (("mica", "holdout", 16, 16),
                                                ("mosaic", "heldout", 14, 10)):
            report = {"total": {"after": dict(exact=96, refused=16, TP=48, TN=48, FN=0, FP=0)},
                      "regressions": [], key: {"after": dict(TP=positives, TN=negatives)}}
            cell, = atlas._project(name, report)
            self.assertEqual((cell["positive"], cell["negative"]), (positives, negatives))
            report["regressions"] = ["old"]
            self.assertEqual(atlas._project(name, report), [])
