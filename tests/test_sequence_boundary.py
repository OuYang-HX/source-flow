"""Window-relative marker positions in inert drawing strips."""
from unittest import TestCase

from jstring import Inspector, Request


FACT = "sequence_boundary"
TERMINATED = dict(model="terminated", marker=0, start=1)
COUNTED = dict(model="counted", marker=0, start=1, countIndex=0)


def strip(values, edits=""):
    return f"def draw():\n a=[{values}]\n{edits} return a[0]\n"


def boundary(src, contract=TERMINATED, path="strip.py"):
    start = src.encode().rindex(b"a[0]")
    req = Request(path, start, start + 4, FACT, contract)
    return Inspector({path: src}).decide(req).answer["facts"][FACT]


class SequenceBoundary(TestCase):
    def check(self, src, contract, comparison, first, path="strip.py"):
        f = boundary(src, contract, path)
        self.assertEqual(f["comparison"], comparison, f.get("reasons"))
        self.assertEqual(f["first"], first)

    def test_first_marker_ignores_prefix_and_suffix(self):
        self.check(strip("0,7,0,4,0"), TERMINATED, "absent", 1)
        self.check(strip("0,7,4,2"), TERMINATED, "present", None)
        self.check(strip("0,0,9"), COUNTED, "absent", 0)

    def test_nonzero_marker_and_shifted_origin(self):
        src = strip("7,1,0,7,2")
        self.check(src, dict(COUNTED, marker=7, start=2, countIndex=1), "absent", 1)
        self.check(src, dict(TERMINATED, marker=7, start=3), "absent", 0)

    def test_extent_excludes_its_far_edge(self):
        src = strip("2,8,3,0,4")
        for model in (TERMINATED, COUNTED):
            self.check(src, dict(model, extent=2), "present", None)
            self.check(src, dict(model, extent=3), "absent", 2)

    def test_count_is_not_window_length_or_last_marker(self):
        self.check(strip("3,6,0,4,0"), COUNTED, "present", 1)
        self.check(strip("1,6,0,4,0"), COUNTED, "absent", 1)
        self.check(strip("1,6,5,0"), COUNTED, "present", 2)

    def test_alias_modifies_both_count_and_marker(self):
        edits = " b=a\n b[2]=0\n"
        self.check(strip("2,5,8,0", edits), COUNTED, "present", 1)
        self.check(strip("2,5,8,0", edits + " b[0]=1\n"), COUNTED, "absent", 1)

    def test_array_copy_isolated_but_slice_shared(self):
        src = "package art\nfunc draw() int {a:=[4]int{2,5,8,0}; b:=a; b[2]=0; return a[0]}\n"
        self.check(src, COUNTED, "absent", 2, "strip.go")
        self.check(src.replace("[4]int", "[]int"), COUNTED, "present", 1, "strip.go")
        rust = "fn draw() -> i32 {let a=[2,5,8,0]; let mut b=a; b[2]=0; return a[0];}"
        self.check(rust, COUNTED, "absent", 2, "strip.rs")

    def test_invalid_window_or_count_slot_is_unknown(self):
        src = strip("1,4,0")
        for contract in (dict(TERMINATED, start=4), dict(TERMINATED, extent=3),
                         dict(COUNTED, countIndex=3)):
            with self.subTest(contract=contract):
                self.assertEqual(boundary(src, contract)["comparison"], "unknown")

    def test_unsupported_mutation_does_not_reuse_initial_state(self):
        for edit in (" a[2]=mix()\n", " a[tone]=0\n"):
            with self.subTest(edit=edit):
                self.assertEqual(boundary(strip("1,4,0", edit), COUNTED)["comparison"], "unknown")

    def test_negative_certificate_needs_the_first_marker_and_matching_policy(self):
        from copy import deepcopy
        from jstring.review import review
        from jstring.review_queue import select
        from jstring.shape_schema import digest
        from tests.test_review_contract import record
        name, src = "panel.py", strip("1,4,0,0"," b=a\n b[1]=6\n")
        report = review(None,{name:src.encode()},[record(name,src,"a[0]")],whole_match=True,
                        facts=FACT,contract=COUNTED)
        self.assertFalse(select(report,"sequence-boundary")[0])
        for change in (dict(first=2),dict(declared=2),dict(policy=None),dict(countIndex=1),
                       dict(offsets=[2]),dict(extent=8),dict(relation="early")):
            altered = deepcopy(report)
            fact = altered["items"][0]["after"]["facts"][FACT]
            fact.update(change)
            fact["evidenceTag"] = digest({k:v for k,v in fact.items() if k!="evidenceTag"})
            self.assertTrue(select(altered,"sequence-boundary")[0])

    def test_contract_errors_are_distinct_from_incomplete_source(self):
        source = strip("1,7,0")
        start = source.index("a[0]")
        for policy in (dict(TERMINATED,countIndex=0), dict(COUNTED,marker=False),
                       dict(TERMINATED,extent=0),dict(COUNTED,start=-1),dict(TERMINATED,marker=32768)):
            decision = Inspector({"panel.py":source}).decide(
                Request("panel.py",start,start+4,FACT,policy))
            self.assertEqual(decision.reason.value,"invalid_input")
