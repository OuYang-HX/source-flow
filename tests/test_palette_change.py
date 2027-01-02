import json
import os
import shutil
from unittest import TestCase

from examples import palette_change as demo
from jstring.review_plan import context_pages
from tests.test_review_contract import record


class PaletteChange(TestCase):
    def test_one_helper_changed_four_questions(self):
        src = demo.BEFORE[demo.FILE].decode()
        rows = [record(demo.FILE, src, "emit(page, copy, spare)", "palette-handoff"),
                record(demo.FILE, src, "page == copy", "palette-equality")]
        batch = demo.compare(rows)
        self.assertEqual(demo.summary(batch), {"object_sharing[0,1]":1, "object_sharing[0,2]":0,
                                               "object_writes":1, "object_comparison":1})
        for page in map(json.loads, context_pages(batch)):
            key = page["group"]["fact"]
            for event in page["context"]["items"]:
                a, b = (event[side]["facts"][key] for side in ("before", "after"))
                self.assertEqual((a["comparison"], b["comparison"]), ("absent", "present"))
                if key == "object_writes":
                    self.assertEqual(b["writeSites"][0]["file"], "Brush.java")
                if key == "object_comparison":
                    self.assertEqual(a["firstDifference"]["path"], [0,1])
                    self.assertTrue(b["expected"])
                    self.assertFalse(b["actual"])
        if shutil.which(os.environ.get("AST_GREP", "ast-grep")):
            full, delta = demo.run(), demo.run_delta()
            self.assertEqual(demo.summary(full), demo.summary(batch))
            self.assertEqual(delta.pop("recordReuse"), dict(baseRecords=2, changedRecords=0, reusedRecords=2,
                                                           headRecords=2, changedFiles=1))
            self.assertEqual(delta, full)
