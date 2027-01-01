"""New evidence extends the active view while keeping old ledger checks independent."""
from contextlib import redirect_stdout
import io
import json
from unittest import TestCase
from unittest.mock import patch

from evaluation.quality import catalog, field_study as study, gaps, layers


class FieldStudy(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cells, cls.base = layers.assemble()

    def test_windows_and_denominators(self):
        for report in study.observations().values():
            self.assertEqual(set(report["splits"]), {"calibration", "heldout"})
            for stats in report["splits"].values():
                self.assertEqual([stats[k] for k in ("inputs", "reached", "regular", "exact", "guards",
                                                      "guardFailures", "wrong", "unknown", "selected", "invalid")],
                                 [16, 16, 12, 12, 4, 0, 0, 0, 10, 0])
        self.assertEqual(layers.fields(study.ROOT), (study.ROOT / "layer.json").read_bytes())

    def test_layers_keep_primary_evidence_and_do_not_double_count(self):
        base = self.base
        data = layers.summary(self.cells, base)
        totals = data["strongestEvidence"]
        self.assertEqual((len(self.cells), sum(totals["codes"].values())), (10527, 957))
        self.assertEqual(data["baseline"]["codes"], base["codes"])
        self.assertEqual(data["cells"], totals["cells"])
        for number, lang in [(1082, "cpp"), (1094, "sql")]:
            cell, = gaps.select(self.cells, number, lang)
            self.assertEqual((cell["previousStatus"], cell["status"], cell["review"]), ("open", "fact", ""))
            self.assertEqual(gaps.select(self.cells, number, lang, True), [])
            item = catalog.lookup(number, lang)
            self.assertEqual(item["additionalFacts"], cell["evidence"]["additionalFacts"])
            self.assertEqual(item["exerciseStatus"], "open")
            self.assertEqual(cell["mappingUsage"], "Prohibited")
        self.assertEqual(len(gaps.select(self.cells, 1045, "cpp", True)), 1)

    def test_cli_and_protected_1045_boundary(self):
        def cli(*args):
            with patch.object(layers, "assemble", return_value=(self.cells, self.base)), redirect_stdout(
                    io.StringIO()) as buf:
                layers.main(list(args))
            return json.loads(buf.getvalue())

        self.assertEqual(cli("CWE-1082", "--language", "cpp")["cells"], {"fact": 1})
        self.assertEqual(cli("1045", "--language", "cpp", "--open-only")["cells"], {"open": 1})
        self.assertEqual(cli("1094", "--language", "sql", "--open-only")["details"], [])
