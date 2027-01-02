"""Reuse raw drawing hits only when their path and source bytes are unchanged."""

from unittest import TestCase

from examples import palette_change as demo
from jstring.review import review
from jstring.review_plan import review_rules
from tests.test_review_contract import record


APIS = (
    (review, dict(facts="syntax", captures="X")),
    (review_rules, dict(plan={"paint": dict(fact="syntax", capture="X")})),
)
BASE = {"keep.js": b"draw(1);", "edit.js": b"draw(2);", "gone.js": b"draw(3);"}
HEAD = {"keep.js": BASE["keep.js"], "edit.js": b"draw(2);\n", "new.js": BASE["gone.js"]}


def hits(files):
    for path, data in files.items():
        source = data.decode()
        yield record(path, source, source.split(";")[0])


class ReviewChanges(TestCase):
    def test_reused_palette_hits_are_solved_against_the_new_helper(self):
        src = demo.BEFORE[demo.FILE].decode()
        rows = [record(demo.FILE, src, "emit(page, copy, spare)", "palette-handoff"),
                record(demo.FILE, src, "page == copy", "palette-equality")]
        batch = review_rules(demo.BEFORE, demo.AFTER, iter(()), plan=demo.PLAN,
                             before_records=iter(rows), after_changes=True)
        self.assertEqual(batch["recordReuse"], dict(baseRecords=2, changedRecords=0,
                         reusedRecords=2, headRecords=2, changedFiles=1))
        self.assertEqual(demo.summary(batch), {"object_sharing[0,1]": 1, "object_sharing[0,2]": 0,
                                               "object_writes": 1, "object_comparison": 1})
        ordinary = demo.compare(rows)
        self.assertNotIn("recordReuse", ordinary)
        self.assertEqual(batch["summary"], ordinary["summary"])
        direct = review(demo.BEFORE, demo.AFTER, [], before_records=rows[:1], after_changes=True,
                        whole_match=True, facts="object_sharing",
                        contract=demo.PLAN["palette-handoff"][0]["contract"])
        item, = direct["items"]
        self.assertEqual([item[side]["facts"]["object_sharing"]["comparison"]
                          for side in ("before", "after")], ["absent", "present"])

    def test_one_pass_records_new_path_and_byte_only_edit(self):
        changes = {name: HEAD[name] for name in ("edit.js", "new.js")}
        for api, options in APIS:
            with self.subTest(api=api.__name__):
                report = api(BASE, HEAD, hits(changes), before_records=hits(BASE),
                             after_changes=True, max_records=6, **options)
                self.assertEqual(report["recordReuse"], dict(baseRecords=3, changedRecords=2,
                                 reusedRecords=1, headRecords=3, changedFiles=2))
                full = api(BASE, HEAD, hits(HEAD), before_records=hits(BASE), **options)
                self.assertNotIn("recordReuse", full)
                self.assertEqual(report["summary"], full["summary"])
                with self.assertRaises(ValueError):
                    api(BASE, HEAD, hits(changes), before_records=hits(BASE),
                        after_changes=True, max_records=5, **options)

    def test_empty_delta_does_not_restore_hits_in_changed_or_deleted_files(self):
        for api, options in APIS:
            with self.subTest(api=api.__name__):
                report = api(BASE, HEAD, [], before_records=hits(BASE), after_changes=True, **options)
                self.assertEqual(report["recordReuse"], dict(baseRecords=3, changedRecords=0,
                                 reusedRecords=1, headRecords=1, changedFiles=2))
                full = api(BASE, HEAD, hits({"keep.js": HEAD["keep.js"]}),
                           before_records=hits(BASE), **options)
                self.assertEqual(report["summary"], full["summary"])

    def test_reject_unchanged_and_deleted_head_paths(self):
        for api, options in APIS:
            for path in ("keep.js", "gone.js"):
                with self.subTest(api=api.__name__, path=path), self.assertRaises(ValueError):
                    api(BASE, HEAD, hits({path: BASE[path]}), before_records=hits(BASE),
                        after_changes=True, **options)

    def test_requires_baseline_and_both_record_streams(self):
        for api, options in APIS:
            for base, old, new in ((None, None, []), (None, [], []), (BASE, None, []), (BASE, [], None)):
                with self.subTest(api=api.__name__, base=base, old=old, new=new), self.assertRaises(ValueError):
                    api(base, HEAD, new, before_records=old, after_changes=True, **options)

    def test_stale_baseline_is_identified_in_each_input_adapter(self):
        for api, options in APIS:
            stale = list(hits(BASE))
            stale[0]["text"] = "draw(4)"
            with self.subTest(api=api.__name__), self.assertRaisesRegex(ValueError,"before record 1"):
                api(BASE, HEAD, [], before_records=stale, after_changes=True, **options)
