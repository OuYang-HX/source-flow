"""The short path still verifies selection, answers and grading."""
from contextlib import redirect_stdout
from copy import copy
from io import StringIO
import json
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from evaluation.quality import branch_probe, panel_hook_study, recheck_site, site_panel
from evaluation.quality.scaling import read


class Recheck(TestCase):
    def test_same_result_uses_one_load_and_one_grade(self):
        trial = panel_hook_study.trial
        with patch.object(branch_probe, "load", wraps=branch_probe.load) as load, \
                patch.object(trial, "score", wraps=trial.score) as grade, \
                patch.object(site_panel.finite_positions, "collect", side_effect=AssertionError):
            result = recheck_site.compare(trial)
        self.assertEqual((load.call_count, grade.call_count), (1, 1))
        self.assertTrue(result["identical"])
        self.assertEqual(result["answers"], 24)
        self.assertNotIn("locate", result["timesNs"])

    def test_different_response_falls_back_to_prior_replay(self):
        trial = panel_hook_study.trial
        original = recheck_site.record_panel.collect

        def different(*args, **options):
            packet, times = original(*args, **options)
            packet["answers"][next(iter(packet["answers"]))]["diagnostic"] = "changed"
            return packet, times

        with patch.object(recheck_site.record_panel, "collect", side_effect=different), \
                patch.object(trial, "observations", wraps=trial.observations) as old:
            result = recheck_site.compare(trial)
        self.assertEqual(old.call_count, 1)
        self.assertFalse(result["identical"])
        self.assertEqual((result["changed"],len(result["firstChanges"])), (1,1))

    def test_reject_modified_rule_layer_digest_or_registration(self):
        for name, field in (("positions.yml", None), ("layer.json", None),
                            ("checks.json", "raw"), ("checks.json", "scores"),
                            ("checks.json", "registration")):
            with self.subTest(file=name,field=field), TemporaryDirectory() as tmp:
                trial = copy(panel_hook_study.trial)
                trial.root = copytree(trial.root, Path(tmp)/"old")
                path = trial.root/name
                if field:
                    path.write_text(json.dumps(dict(read(path), **{field: "changed"})),encoding="utf-8")
                else:
                    path.write_bytes(path.read_bytes()+b" ")
                with self.assertRaises(ValueError):
                    recheck_site.compare(trial)

    def test_compact_output_and_shared_identity(self):
        output = StringIO()
        with patch.object(recheck_site, "engine_digest", return_value="frozen") as engine, redirect_stdout(output):
            code = recheck_site.main(["--brief","panel_hook_study","panel_base_study"])
        self.assertEqual((code,engine.call_count),(0,2))
        data = json.loads(output.getvalue())
        self.assertEqual((data["studies"],data["answers"],data["changed"]),(2,56,{}))
        self.assertTrue(data["identical"])
        with patch.object(recheck_site, "engine_digest", side_effect=["before","after"]):
            with self.assertRaisesRegex(ValueError, "engine changed"):
                recheck_site.compare(panel_hook_study.trial)
