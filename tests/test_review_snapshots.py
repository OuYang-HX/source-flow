"""Lazy review inputs cannot redirect validated selections."""
import unittest

from jstring.review import review
from tests.test_review_contract import record


PATH = "Paper.java"
SOURCE = "class Paper { boolean draw(){ return 8>3; } }"
EDIT = SOURCE.replace("8>3", "8<3")


class ReviewSnapshots(unittest.TestCase):
    def test_same_width_edit_cannot_validate_against_an_old_tree(self):
        for side in ("before", "after"):
            with self.subTest(side=side):
                before = {PATH: SOURCE.encode()}
                after = before.copy()

                def rows():
                    target = before if side == "before" else after
                    target[PATH] = EDIT.encode()
                    yield record(PATH, EDIT, "8<3")

                original = [record(PATH, SOURCE, "8>3")]
                with self.assertRaisesRegex(ValueError, side + " record 1: match range"):
                    review(before, after, rows() if side == "after" else original,
                           before_records=rows() if side == "before" else original,
                           whole_match=True, facts="truth", contract={"model": "java32"})

    def test_unambiguous_normalized_label_on_each_side(self):
        data = {PATH: SOURCE.encode()}
        item = record(PATH, SOURCE, "8>3")
        twin = record(PATH, SOURCE, "8>3")
        twin["metaVariables"]["single"]["$X"] = record(PATH, SOURCE, "3")
        for binding in ("X", "$X", {"paint": "X"}):
            for left, right, side in ((item, twin, "after"), (twin, item, "before")):
                with self.subTest(binding=binding, side=side):
                    with self.assertRaisesRegex(ValueError, side + " record 1: .*ambiguous"):
                        review(data, data, [right], before_records=[left], captures=binding)

    def test_fact_and_record_iterators_cannot_redirect_bindings_or_options(self):
        before = {PATH: SOURCE.encode()}
        after = before.copy()
        bindings = {"paint": "X"}
        options = {"model": "java32"}
        row = record(PATH, SOURCE, "8>3")

        def facts():
            options.clear()
            after.clear()
            yield "truth"

        def rows():
            before.clear()
            bindings["paint"] = "Y"
            yield row

        result = review(before, after, rows(), before_records=[row],
                        captures=bindings, facts=facts(), contract=options)
        item, = result["items"]
        self.assertEqual(item["capture"], "X")
        self.assertEqual(result["changedFiles"], [])
        for side in ("before", "after"):
            self.assertTrue(item[side]["facts"]["truth"]["complete"])
            self.assertEqual(item[side]["byteOffset"], row["range"]["byteOffset"])
