"""Plan contexts can explain a caption change without exposing its text."""

import json
from unittest import TestCase

from examples.linked_caption import AFTER, BEFORE, FILE, PLAN
from jstring.review_plan import context_json, context_pages, review_rules
from tests.test_review_contract import record


def batch(after):
    hit = record(FILE, BEFORE[FILE].decode(), "Labels.badge(title)", "caption-selection")
    captures = hit["metaVariables"]["single"]
    captures["TITLE"] = captures.pop("X")
    return review_rules(BEFORE, after, [hit], before_records=[hit], plan=PLAN)


class OriginContextPlan(TestCase):
    def check_paths(self, item):
        for side, sources in (("before", BEFORE), ("after", AFTER)):
            origins = item[side]["facts"]["argument_sources"]["originPaths"]
            self.assertIsInstance(origins, dict)
            self.assertIs(type(origins["omitted"]), int)
            self.assertGreaterEqual(origins["omitted"], 0)
            paths = origins["paths"]
            self.assertIsInstance(paths, list)
            self.assertGreaterEqual(len(paths), 2)
            for index, path in enumerate(paths):
                self.assertIsInstance(path, dict)
                hops = path["hops"]
                self.assertIsInstance(hops, list)
                self.assertTrue(hops)
                for hop in hops:
                    self.assertIsInstance(hop["role"], str)
                    data = sources[hop["file"]]
                    span = hop["byteOffset"]
                    self.assertTrue(0 <= span["start"] < span["end"] <= len(data))
                    self.assertEqual(hop["line"], 1 + data[:span["start"]].count(b"\n"))
                if index < 2:
                    lines = {h["line"] for h in hops if h["file"] == "Board.java"}
                    self.assertEqual(lines, {3 - index})
            payload = json.dumps(origins)
            for token in ("rose", "lake", "pond", "plot-", "north", "south", "Labels.badge",
                          '"text":', '"value":', '"hash":', '"digest":'):
                self.assertNotIn(token, payload)
            self.assertNotRegex(payload, r"[0-9a-fA-F]{32,}")

    def test_explanation_prioritizes_changed_caller_on_both_sides(self):
        plan = batch(AFTER)
        original = context_json(plan)
        self.assertNotIn(b'"originPaths"', original)
        group, = json.loads(context_json(plan, explain_origins=True))["groups"]
        item, = group["context"]["items"]
        self.check_paths(item)
        page, = context_pages(plan, explain_origins=True)
        self.assertEqual(json.loads(page)["context"]["items"], [item])
        self.assertEqual(context_json(plan), original)

    def test_explanations_do_not_change_text_change_queue_membership(self):
        for after, count in ((BEFORE, 0), (AFTER, 1)):
            plan = batch(after)
            for enabled in (False, True):
                with self.subTest(count=count, enabled=enabled):
                    group, = json.loads(context_json(plan, explain_origins=enabled))["groups"]
                    self.assertEqual(len(group["context"]["items"]), count)
