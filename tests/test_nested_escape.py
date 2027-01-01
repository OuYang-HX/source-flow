"""Follow a drawing exception through nested calls to a named entry."""

from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_exception_calls import FACT, OPTIONS, POINT, QUEUE, fact
from tests.test_review_contract import record


PATH = "brush.py"
ENTRY = dict(OPTIONS, entry="service")
HEAD = """def stroke(p, q):
    if p != 0:
        raise ValueError()

def paint(p, q):
    stroke(p, q)

def service(p, q):
"""
SKIP = HEAD + """    if p == 0:
        return
    try:
        paint(q, p)
    except ValueError:
        raise
"""
REPLACE = SKIP.replace("        raise\n", "        raise ValueError()\n")


def page(src, path=PATH, point=POINT, **changes):
    return review(None, {path: src.encode()}, [record(path, src, point)],
                  whole_match=True, facts=FACT, contract=dict(ENTRY, **changes))


def request(src, options):
    start = src.encode().rindex(POINT.encode())
    return Request(PATH, start, start + len(POINT.encode()), FACT, options)


class NestedEscape(TestCase):
    def check(self, report, visits, propagated, exceptional, matching):
        f = fact(report)
        self.assertEqual(f["comparison"], "present" if matching else "absent", f.get("reasons"))
        self.assertEqual(f["visits"], visits)
        self.assertEqual(f["reached"], [i for i, count in enumerate(visits) if count])
        self.assertEqual(f["propagated"], propagated)
        self.assertEqual(f["exceptional"], exceptional)
        self.assertEqual(f["matching"], matching)
        self.assertEqual(bool(select(report, QUEUE)[0]), bool(matching))
        return f

    def test_skipped_rows_swapped_arguments_and_original_exception(self):
        f = self.check(page(SKIP), [0, 0, 1, 1], [3], [3], [3])
        for field, name in (("entry", "service"), ("owner", "paint")):
            site = f[field]
            self.assertEqual(site["file"], PATH)
            self.assertEqual(site["byteOffset"]["start"], SKIP.index("def " + name))

    def test_replacement_at_entry_has_a_fresh_origin(self):
        self.check(page(REPLACE), [0, 0, 1, 1], [3], [3], [])

    def test_same_helper_and_input_at_an_unselected_site(self):
        src = HEAD + """    try:
        paint(p, q)
    except ValueError:
        stroke(p,q)
"""
        self.check(page(src), [1, 1, 1, 1], [2, 3], [2, 3], [])

    def test_repeated_visit_can_supply_the_escaping_exception(self):
        src = HEAD + """    try:
        paint(p, q)
    except ValueError:
        paint(p, q)
    paint(p, q)
    paint(p, q)
"""
        # Three normal visits or two throwing visits both saturate at two.
        self.check(page(src), [2, 2, 2, 2], [2, 3], [2, 3], [2, 3])

    def test_named_entry_and_owner_only_batches_are_isolated(self):
        view = Inspector({PATH: REPLACE})
        named = request(REPLACE, ENTRY)
        local = request(REPLACE, OPTIONS)
        for batch in ((named, local, named), (local, named, local)):
            for query, result in zip(batch, view.decide_many(batch), strict=True):
                f = result.answer["facts"][FACT]
                if query is named:
                    self.assertEqual(f["matching"], [])
                    self.assertEqual(f["visits"], [0, 0, 1, 1])
                else:
                    self.assertEqual(f["matching"], [2, 3])
                    self.assertNotIn("entry", f)
                    self.assertNotIn("visits", f)

    def test_recomputed_digest_does_not_validate_forged_entry_or_counts(self):
        original = page(REPLACE)
        self.assertFalse(select(original, QUEUE)[0])
        for change in ("visits", "entry"):
            with self.subTest(change=change):
                altered = deepcopy(original)
                f = fact(altered)
                if change == "visits":
                    f["visits"][3] = 2
                else:
                    f["entry"] = deepcopy(f["owner"])
                f["evidenceTag"] = digest({k: v for k, v in f.items() if k != "evidenceTag"})
                self.assertTrue(select(altered, QUEUE)[0])

    def test_java_this_receiver(self):
        src = """class Page {
    void stroke(int p, int q) { if (q == 0) { throw new IllegalArgumentException(); } }
    void paint(int p, int q) { this.stroke(p, q); }
    void service(int p, int q) { this.paint(q, p); }
}
"""
        report = page(src, "Page.java", "this.stroke(p, q)", receiver="exact")
        self.check(report, [1, 1, 1, 1], [0, 1], [0, 1], [0, 1])

    def test_invalid_contract_options(self):
        view = Inspector({PATH: SKIP})
        for changes in (dict(entry=""), dict(entry=True), dict(branches="all"),
                        dict(receiver="any")):
            with self.subTest(changes=changes):
                result = view.decide(request(SKIP, dict(ENTRY, **changes)))
                self.assertEqual(result.reason.value, "invalid_input")

    def test_boundary_does_not_assume_call_reachability(self):
        never = HEAD + "    return\n"
        reply = page(never)
        self.assertEqual(fact(reply)["comparison"],"unknown")
        self.assertTrue(select(reply,QUEUE)[0])
        for options in (dict(OPTIONS,receiver="exact"),dict(ENTRY,entryFile=PATH)):
            self.assertEqual(Inspector({PATH:SKIP}).decide(request(SKIP,options)).reason.value,
                             "invalid_input")

    def test_cleanup_can_replace_the_first_origin(self):
        src = HEAD + ("    try:\n        paint(p, q)\n"
                      "    finally:\n        stroke(q,p)\n")
        self.check(page(src),[1,1,1,1],[2,3],[1,2,3],[2])
