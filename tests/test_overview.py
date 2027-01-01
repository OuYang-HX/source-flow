"""Offline checks for the merged evidence overview."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import unittest
from unittest.mock import patch

from evaluation.quality import overview


def cell(number, lang, status, named=False, need="flow"):
    return dict(cwe=number, language=lang, status=status,
                explicitlyNamed=named, primaryEvidence=need)


class OverviewTests(unittest.TestCase):
    def setUp(self):
        self.cells = [
            cell(1, "java", "pair", True), cell(1, "java", "fact", True),
            cell(1, "java", "fact", True), cell(1, "python", "juliet"),
            cell(2, "java", "open"), cell(2, "python", "outside"),
            cell(3, "java", "outside"), cell(4, "python", "open", True),
            cell(5, "java", "pair", True, "syntax"), cell(5, "python", "open", False, "syntax"),
        ]

    def test_distinct_counts(self):
        data = overview.summarize(self.cells)
        self.assertEqual(data, overview.summarize(reversed(self.cells)))
        self.assertEqual(data["total"]["codes"], dict(juliet=1, mixed=1, outside=1, open=1, pair=1))
        self.assertEqual(data["total"]["cells"], dict(juliet=1, fact=1, outside=2, open=3, pair=1))
        self.assertEqual(data["total"]["explicitlyNamed"], dict(fact=1, open=1, pair=1))
        self.assertEqual(data["byLanguage"]["java"]["codes"], dict(fact=1, open=1, outside=1, pair=1))
        self.assertEqual(data["byPrimaryEvidence"]["syntax"]["codes"], dict(pair=1))

    def test_filter_before_ranking_and_candidates_after_ranking(self):
        data = overview.summarize(self.cells, without_fact=True)
        self.assertEqual(data["candidates"], dict(pair=[5], mixed=[2], open=[4]))
        self.assertEqual(data["total"]["cells"], dict(open=3, outside=1, pair=1))
        data = overview.summarize(self.cells, language="java", primary="flow")
        self.assertEqual(data["candidates"]["open"], [2])
        self.assertEqual(data["total"]["codes"], dict(fact=1, open=1, outside=1))
        self.assertEqual(overview.summarize(self.cells, named_only=True)["total"]["codes"],
                         dict(fact=1, open=1, pair=1))
        self.assertEqual(overview.summarize(self.cells, primary="value")["total"]["cells"], {})

    def test_cli(self):
        def run(*args):
            with patch.object(overview.layers, "assemble", return_value=(self.cells, {"version": "v"})):
                with redirect_stdout(io.StringIO()) as out:
                    overview.main(args)
                return out.getvalue()

        self.assertIn("CWE-5", run())
        self.assertNotIn("CWE-5", run("--limit", "0"))
        result = json.loads(run("--language", "Java", "--primary-evidence", "syntax",
                                "--named-only", "--without-fact", "--limit", "0", "--json"))
        self.assertEqual(result["candidates"]["pair"], [5])
        self.assertEqual(result["version"], "v")

    def test_bad_options(self):
        for args in (["--language", "bad"], ["--primary-evidence", "bad"], ["--limit", "-1"]):
            with self.subTest(args=args), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as err:
                overview.main(args)
            self.assertEqual(err.exception.code, 2)

    def test_current_layers(self):
        cells, _ = overview.layers.assemble()
        data = overview.summarize(cells)
        self.assertEqual(sum(data["total"]["codes"].values()), len({c["cwe"] for c in cells}))
        self.assertEqual(sum(data["total"]["cells"].values()), len(cells))
        self.assertEqual(sum(data["total"]["explicitlyNamed"].values()),
                         sum(c["explicitlyNamed"] for c in cells))
        self.assertEqual(data["total"]["cells"], overview.layers.strongest(cells)["cells"])


if __name__ == "__main__":
    unittest.main()
