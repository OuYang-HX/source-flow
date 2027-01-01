from collections import Counter
from pathlib import Path
import shutil
import subprocess
import tempfile
from unittest import TestCase

from evaluation.quality import layers, sigil_study as study


class SigilPanel(TestCase):
    def test_frozen_inputs_and_solving(self):
        first = study.ROOT.with_name("sigil_first")
        before, after = (study.observations(root) for root in (first, study.ROOT))
        self.assertEqual(before["scan"], after["scan"])
        scan = after["scan"]["totals"]
        self.assertEqual((scan["inputs"], scan["reached"], scan["unlabelled"]), (504, 504, 126))
        blobs = []
        for root in (first, study.ROOT):
            checks = study.read(root / "checks.json")
            blobs.append(study.branch_probe.load(root / "replies.json.gz", checks["raw"]))
        self.assertEqual(blobs[0]["hits"], blobs[1]["hits"])
        for k, c in study.tasks().items():
            if c["language"] != "go":
                self.assertEqual(blobs[0]["answers"][k], blobs[1]["answers"][k])
        for panel, solved, kept, retained in ((before, 288, 360, 24), (after, 336, 336, 0)):
            counts = sum((panel[m]["total"] for m in study.MODELS), Counter())
            self.assertEqual((counts["exact"], counts["selected"], counts["fp"]), (solved, kept, retained))
            self.assertEqual((counts["tp"], counts["guards"], counts["guardFailures"]), (168, 168, 0))
            self.assertFalse(sum(counts[n] for n in ("missing", "wrong", "fn")))
            self.assertEqual(counts["exact"] + counts["unknown"], 336)
        for model in study.MODELS:
            for group in after[model]["splits"].values():
                self.assertEqual((group["exact"], group["guards"], group["tp"], group["tn"]), (28, 14, 14, 14))

    def test_registered_scripts_in_autocrlf_checkout(self):
        if not shutil.which("git"):
            self.skipTest("requires Git checkout filters")
        source = Path(__file__).resolve().parents[1]
        scripts = study.register()["scripts"]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)

            def git(*args):
                subprocess.run(["git", "-c", "core.autocrlf=true", "-c", "core.safecrlf=false", *args],
                               cwd=root, capture_output=True, check=True, timeout=15)

            git("init", "--quiet")
            shutil.copyfile(source / ".gitattributes", root / ".gitattributes")
            paths = []
            for name in scripts:
                path = next(Path("evaluation") / part / name for part in ("quality", "cwe")
                            if (source / "evaluation" / part / name).is_file())
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source / path, target)
                paths.append(target)
            git("add", ".")
            for path in paths:
                path.unlink()
            git("checkout", "--", ".")
            self.assertEqual({p.name: study.panel.digest(p) for p in paths}, scripts)

    def test_independent_language_cells(self):
        cells = {k for k, facts in layers.entries().items() if any(e["report"] == "sigil.md" for e in facts)}
        self.assertEqual(cells, {(n, lang) for n in range(160, 166) for lang in study.sigil_cases._SUFFIX})
