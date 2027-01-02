"""Go palette views expose specific backing slots, including nested rows."""

from unittest import TestCase

from jstring import Inspector, Request
from tests.test_object_writes import FACT as WRITES, LOCAL
from tests.test_sharing_helpers import ARGS, CALL, FACT


PATH = "page.go"
BASE = "base := []int{1, 2, 3, 4}"
EDIT = "func edit(row []int) { row[0] = 9 }"


def observe(lines, helper="", params="", writes=False):
    site, fact, options = ("emit(view)", WRITES, LOCAL) if writes else (CALL, FACT, ARGS)
    body = "\n    ".join([*lines, site])
    src = f"package art\n{helper}\nfunc paint({params}) {{\n    {body}\n}}\n"
    start = src.encode().index(site.encode())
    req = Request(PATH, start, start + len(site), fact, options)
    return Inspector({PATH: src}).decide(req).answer["facts"][fact]


class GoPaletteViews(TestCase):
    def test_visible_intersection_and_adjacent_ranges(self):
        for left, right, expected in (("[:3]", "[2:]", "present"), ("[:]", "[1:2]", "present"),
                                      ("[:2]", "[2:]", "absent"), ("[1:2]", "[3:4]", "absent")):
            with self.subTest(left=left, right=right):
                f = observe([BASE, "a := base" + left, "b := base" + right])
                self.assertEqual(f["comparison"], expected)
                if expected == "absent":
                    self.assertEqual(f["relation"], "separate")

    def test_disjoint_outer_views_can_share_a_row(self):
        for second, expected in (("row", "nested"), ("[]int{4}", "separate")):
            with self.subTest(second=second):
                f = observe(["row := []int{4}", "base := [][]int{row, " + second + "}",
                             "a := base[:1]", "b := base[1:]"])
                self.assertEqual(f["relation"], expected)

    def test_returned_subview_offsets_compose_on_write(self):
        helpers = """func crop(rows [][]int) [][]int { return rows[1:] }
func tint(rows [][]int, ink []int) { rows[0] = ink }"""
        # The second crop starts at backing index two. Read through the original outer slice.
        for index, expected in ((1, "separate"), (2, "same")):
            with self.subTest(index=index):
                f = observe(["base := [][]int{[]int{1}, []int{2}, []int{3}}",
                             "tail := base[1:]", "tip := crop(tail)", "b := []int{8}",
                             "tint(tip,b)", f"a := base[{index}]"], helpers)
                if expected == "same":
                    self.assertEqual(f["comparison"], "present")
                else:
                    self.assertEqual(f["relation"], expected)

    def test_only_the_written_slot_matters_even_when_views_overlap(self):
        for offset, expected in ((0, "absent"), (1, "present"), (2, "present"), (3, "absent")):
            with self.subTest(offset=offset):
                f = observe([BASE, "view := base[1:3]", f"brush := base[{offset}:]",
                             "seal(view)", "edit(brush)"], EDIT, writes=True)
                self.assertEqual(f["comparison"], expected)

    def test_seal_follows_only_visible_rows_and_their_visible_slots(self):
        for offset, expected in ((0, "absent"), (1, "present"), (2, "absent")):
            with self.subTest(offset=offset):
                f = observe([BASE, "hidden := base[:1]", "shown := base[1:2]",
                             "rows := [][]int{hidden, shown}", "view := rows[1:]",
                             f"brush := base[{offset}:]", "seal(view)", "edit(brush)"],
                            EDIT, writes=True)
                self.assertEqual(f["comparison"], expected)

    def test_unsupported_or_invalid_views(self):
        for bounds in ("[1:1]", "[1:2:3]", "[1:5]", "[n:]"):
            with self.subTest(bounds=bounds):
                f = observe([BASE, "a := base" + bounds, "b := base[:2]"],
                            params="n int" if "n" in bounds else "")
                self.assertEqual(f["comparison"], "unknown")

    def test_overlapping_copy_preserves_original_references(self):
        rows = ["base := [][]int{[]int{1}, []int{2}, []int{3}}", "a := base[1]",
                "n := copy(base[1:], base[:2])", "b := base[n]"]
        self.assertEqual(observe(rows)["relation"], "same")
        rows[1] = "a := base[0]"
        self.assertEqual(observe(rows)["relation"], "separate")

    def test_overlap_proof_uses_absolute_positions(self):
        data = observe([BASE, "a := base[1:3]", "b := base[2:]"])
        self.assertEqual(data["relation"], "overlap")
        self.assertEqual(data["overlaps"], [dict(left=0, right=1, backing=0, start=2, end=3)])
        self.assertEqual(observe([BASE, "a := base[1:]", "b := a[:2]", "a = base[1:3]"])["relation"], "same")

    def test_copy_write_footprint_stops_at_the_shorter_length(self):
        helper = "func edit(dst []int, src []int) { copy(dst,src) }"
        for place, expected in ((1,"present"),(2,"absent")):
            f = observe([BASE, f"view := base[{place}:{place+1}]", "seal(view)",
                         "edit(base[1:],base[:1])"], helper, writes=True)
            self.assertEqual(f["comparison"],expected)
            self.assertEqual(f["marker"]["protectedCells"],[[0,place]])
            self.assertEqual(f["writes"][0]["index"],1)
            self.assertEqual(f["writes"][0]["method"],"copy")

    def test_queue_rechecks_cell_geometry(self):
        from jstring.review import review
        from jstring.review_queue import select
        from jstring.shape_schema import digest
        from tests.test_review_contract import record
        src = "package art\nfunc draw(){\n    " + "\n    ".join(
            [BASE,"a := base[:2]","b := base[2:]",CALL]) + "\n}"
        report = review(None,{PATH:src.encode()},[record(PATH,src,CALL)],whole_match=True,
                        facts=FACT,contract=ARGS)
        self.assertFalse(select(report,"object-sharing")[0])
        f = report["items"][0]["after"]["facts"][FACT]
        f["objects"][1]["start"] = 1
        f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
        self.assertTrue(select(report,"object-sharing")[0])
