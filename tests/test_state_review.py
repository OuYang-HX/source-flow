"""Demand-driven PR projection, evidence, CLI diagnostics and privacy boundaries."""
from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from jstring import Inspector
from jstring.cli import main
from jstring.git_snapshot import GitPair
from jstring.review import review
from jstring.review_context import context_json, context_pages


def record(raw, token, file="View.java"):
    position = raw.rindex(token)
    data = {"text": token.decode(), "range": {"byteOffset": {"start": position, "end": position + len(token)}}}
    return dict(data, file=file, ruleId="layout", metaVariables={"single": {"WIDTH": data}})


VIEW = b"""class View {
    static int pad(int n){return n+1;}
    static int width(){
        int margin=2;
        int size=3;
        return pad(size);
    }
}
"""


def compare(old, new, token=b"pad(size)", *, mode="state", paired=False, values=False):
    items = review({"View.java": old}, {"View.java": new}, [record(new, token)],
                   before_records=[record(old, token)] if paired else None,
                   captures="WIDTH", facts=mode, include_values=values)["items"]
    assert len(items) == 1
    return items[0]


class StateReviewTests(unittest.TestCase):
    def test_scalar_capture_ignores_unrelated_local_only_on_full_proof(self):
        for paired in (True, False):
            for expr in (b"pad(size)", b"pad(3)"):
                with self.subTest(paired=paired, expr=expr):
                    base = VIEW.replace(b"pad(size)", expr)
                    head = base.replace(b"margin=2", b"margin=880")
                    item = compare(base, head, expr, paired=paired, values=True)
                    self.assertEqual(item["status"], "unchanged", item)
                    self.assertFalse(item["needsReview"])
                    for side in ("before", "after"):
                        state = item[side]["facts"]["state"]
                        self.assertTrue(state["expressionOnly"])
                        self.assertEqual(state["value"], 4)
                        self.assertIn("signature", [step["role"] for step in state["evidence"]])

    def test_a_consumer_does_not_change_the_observation_at_its_argument(self):
        base = VIEW.replace(b"return pad(size);", b"paint(pad(size));\n        return 0;")
        item = compare(base, base.replace(b"margin=2", b"margin=333"))
        self.assertEqual(item["status"], "unchanged", item)

    def test_relevant_changes_always_require_review_even_if_value_matches(self):
        for original, replacement in [(b"n+1", b"n+2"), (b"n+1", b"n+0+1"),
                                      (b"size=3", b"size=1+2"), (b"size=3", b"size=9"),
                                      (b"int width()", b"int width(int offset)"),
                                      (b"class View", b"final class View")]:
            with self.subTest(replacement=replacement):
                item = compare(VIEW, VIEW.replace(original, replacement))
                self.assertTrue(item["needsReview"])
                self.assertIn("state-changed", item["reasons"])
        modified = VIEW.replace(b"margin=2", b"margin=77")
        item = compare(VIEW, modified, mode="state,syntax")
        self.assertIn("scope-changed", item["reasons"])
        unit = review({"View.java": VIEW}, {"View.java": modified}, facts="state")
        self.assertTrue(any(x["needsReview"] for x in unit["items"] if x["after"]["scope"][-1] == "width"))

    def test_guards_unknown_prior_calls_and_unmapped_sites_cannot_silence_a_change(self):
        for before in [b"if (size>10) return 0;", b"paint(size);"]:
            src = VIEW.replace(b"        return pad", b"        " + before + b"\n        return pad")
            item = compare(src, src.replace(b"margin=2", b"margin=3"))
            self.assertTrue(item["needsReview"])
        item = compare(VIEW, VIEW.replace(b"return pad", b"return   pad"), paired=True)
        self.assertEqual(item["status"], "changed")
        self.assertIn("position-not-mapped", item["reasons"])

    def test_all_reuses_the_selected_proof_and_legacy_value_stays_lazy(self):
        src = VIEW.replace(b"pad(size)", b"pad(3)")
        item = compare(src, src, b"pad(3)", mode="all", values=True)
        self.assertEqual(item["status"], "unchanged", item["reasons"])
        full = item["after"]["facts"]
        self.assertEqual(full["value"]["basis"], "state")
        self.assertEqual(full["value"]["value"], 4)
        mod = b"def draw():\n    width=2\n    width+=3\n    return width"
        i = mod.rindex(b"width")
        ins = Inspector({"draw.py": mod})
        self.assertFalse(ins.at("draw.py", i, i+5, facts="value")["facts"]["value"]["complete"])
        self.assertIsNone(ins._dataflow)
        pair = ins.at("draw.py", i, i+5, facts="value,state")["facts"]
        self.assertEqual(pair["value"]["value"], 5)

    def test_state_and_constraints_privacy_for_full_and_short_views(self):
        base = VIEW.replace(b"size=3", b"size=652132")
        head = base.replace(b"size=652132", b"size=812434")
        opts = dict(captures="WIDTH", facts="state,constraints,value,reaching,ir,dominance,types")
        rows = [record(head, b"pad(size)")]
        inputs = ({"View.java": base}, {"View.java": head}, rows)
        public = review(*inputs, **opts)
        full = review(*inputs, **opts, include_values=True)
        self.assertTrue(public["items"][0]["needsReview"])
        for side in ("before", "after"):
            facts = public["items"][0][side]["facts"]
            self.assertNotIn("value", facts["state"])
            self.assertNotIn("value", facts["value"])
            self.assertNotIn("interval", facts["constraints"])
        self.assertEqual(full["items"][0]["after"]["facts"]["state"]["value"], 812435)
        self.assertEqual(full["items"][0]["before"]["facts"]["constraints"]["interval"]["upper"], 652133)
        for text in [json.dumps(public), context_json(full).decode(), b"".join(context_pages(full)).decode()]:
            for value in ("652132", "652133", "812434", "812435"):
                self.assertNotIn(value, text)
        self.assertEqual(context_json(public), context_json(full))
        compact = json.loads(context_json(full))["items"][0]["after"]["facts"]
        self.assertIn(["View.java", 2, "callee"], compact["state"]["evidence"])
        self.assertEqual(compact["reaching"]["reachingLines"], [5])
        self.assertNotIn("edges", compact["ir"])
        self.assertTrue(compact["dominance"]["blocks"] > 0)

    def test_literal_text_and_map_keys_do_not_escape(self):
        raw = b'def draw():\n    box={"hidden-width":"unpublished-label"}\n    return box["hidden-width"]'
        head = raw.replace(b"unpublished-label", b"next-label")
        rows = [record(head, b'box["hidden-width"]', "View.py")]
        opts = dict(facts="state", captures="WIDTH")
        args = ({"View.py": raw}, {"View.py": head}, rows)
        public = review(*args, **opts)
        full = review(*args, include_values=True, **opts)
        self.assertEqual(full["items"][0]["after"]["facts"]["state"]["value"], "next-label")
        for text in (json.dumps(public), context_json(full).decode()):
            for token in ("hidden-width", "unpublished-label", "next-label"):
                self.assertNotIn(token, text)

    def test_unknown_results_keep_their_reason_and_location(self):
        head = VIEW.replace(b"pad(size)", b"custom(size)")
        item = compare(head, head, b"custom(size)")
        self.assertEqual(item["status"], "unresolved")
        state = item["after"]["facts"]["state"]
        self.assertIn("unresolved direct call", state["reasons"])
        self.assertIn({"file": "View.java", "role": "unresolved-call", "line": 6},
                      [{k: v for k, v in p.items() if k != "byteOffset"} for p in state["evidence"]])

    def test_cli_cache_and_stats_keep_report_stream_valid(self):
        src = b"def width(n):\n    return n+1\n"
        pair = GitPair("a"*40, "b"*40, {"v.py": src}, {"v.py": src.replace(b"+1", b"+2")})
        with tempfile.TemporaryDirectory() as root, patch("jstring.git_snapshot.read_pair", return_value=pair):
            results = []
            for _ in range(2):
                stream, diag = io.StringIO(), io.StringIO()
                with redirect_stdout(stream), redirect_stderr(diag):
                    rc = main(["review", "--units", "--base", pair.base_id, "--cache-dir", str(Path(root) / "cache"),
                               "--facts", "parameters", "--stats", "v.py"])
                self.assertEqual(rc, 0, diag.getvalue())
                results.append((json.loads(stream.getvalue()), json.loads(diag.getvalue())))
            self.assertEqual(results[0][0], results[1][0])
            self.assertGreater(results[0][1]["cacheWrites"], 0)
            self.assertEqual(results[1][1]["cacheHits"], 2)
            self.assertEqual(results[1][1]["afterEvaluated"], 0)

    def test_repository_fixture_and_ast_grep_captures(self):
        from runpy import run_path

        root = Path(__file__).resolve().parents[1]
        sample = run_path(str(root / "examples" / "dataflow_review.py"))
        answers, report = sample["example"]()
        self.assertEqual([item["facts"]["state"].get("value") for item in answers], [4, 7, 3, None])
        self.assertEqual(answers[-1]["facts"]["constraints"]["interval"], {"lower": 3, "upper": 10})
        self.assertEqual([item["status"] for item in report["items"]],
                         ["unchanged", "impacted", "unchanged", "unresolved"])
        self.assertEqual([item["after"]["scope"][-1] for item in json.loads(context_json(report))["items"]],
                         ["mirrored", "bounded"])

    def test_cache_version_matches_the_checkout(self):
        import tomllib
        import jstring

        root = Path(__file__).resolve().parents[1]
        self.assertEqual(jstring.__version__, tomllib.loads(
            (root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"])
        lock = tomllib.loads((root / "uv.lock").read_text(encoding="utf-8"))
        self.assertEqual([package["version"] for package in lock["package"]
                          if package["name"] == "source-flow"], [jstring.__version__])

    def test_local_parser_wheels_match_the_lock(self):
        import hashlib
        import tomllib

        root = Path(__file__).resolve().parents[1]
        lock = tomllib.loads((root / "uv.lock").read_text(encoding="utf-8"))
        local = [p for p in lock["package"] if "path" in p["source"]]
        self.assertTrue(local)
        for package in local:
            wheel = root / package["source"]["path"]
            with self.subTest(wheel=wheel.name):
                self.assertEqual([item["hash"] for item in package["wheels"] if item["filename"] == wheel.name],
                                 ["sha256:" + hashlib.sha256(wheel.read_bytes()).hexdigest()])
