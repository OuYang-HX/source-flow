"""Compare batched drawing observations with independent single requests."""
from unittest import TestCase

from jstring import Inspector, Request


FILE = "Board.java"
BOARD = {FILE: """
class Board {
    // 画板上的色块
    static void paint(boolean dark) {
        Object a = new Object();
        Object b = new Object();
        Object c = a;
        show(a,a);
        show(a,null);
        if (dark) { c = b; }
        show(a,c);
        panel(a,b);
        show(a,b);
    }
    static void sketch() {
        Object tile = new Object();
        panel(tile,tile);
    }
    static void panel(Object x, Object y) { show(x,y); }
    static void unused(Object ink) { show(ink,ink); }
}
"""}


def query(call, **changes):
    start = BOARD[FILE].encode().index(call.encode())
    options = dict(scope="arguments", entry="paint", observer="show")
    options.update(changes)
    return Request(FILE, start, start + len(call.encode()), "object_paths", options)


def fact(result):
    return result.answer["facts"]["object_paths"]


class JavaObservedBatch(TestCase):
    def compare(self, items, relations=None):
        singles = [Inspector(BOARD).decide(item) for item in items]
        view = Inspector(BOARD)
        batch = view.decide_many(items)
        self.assertEqual(batch, singles)
        if relations is not None:
            self.assertEqual([fact(item)["relation"] for item in batch], relations)
        return view, batch, singles

    def test_three_sites_in_request_order(self):
        self.compare([query("show(a,b)"), query("show(a,a)"), query("show(a,c)")],
                     ["distinct", "must", "may"])

    def test_two_entries_at_one_site(self):
        paint = query("show(x,y)")
        sketch = query("show(x,y)", entry="sketch")
        self.compare([sketch, paint, sketch], ["must", "distinct", "must"])

    def test_null_and_unvisited_sites_are_local(self):
        self.compare([query("show(a,a)"), query("show(a,null)"), query("show(ink,ink)"),
                      query("show(a,b)")], ["must", "unknown", "unknown", "distinct"])

    def test_duplicate_evidence_is_independent(self):
        item = query("show(x,y)")
        view, batch, singles = self.compare([item, item], ["distinct", "distinct"])
        observations = fact(batch[0])["observations"]
        self.assertTrue(observations[0]["context"])
        observations[0]["context"][0].clear()
        observations.clear()
        self.assertEqual(batch[1], singles[1])
        self.assertEqual(view.decide(item), singles[0])
        self.assertEqual(view.decide_many([item]), singles[:1])

    def test_changed_role_and_invalid_options(self):
        call = "show(a,a)"
        valid = query(call)
        _, batch, _ = self.compare([valid, query(call, observer="display"),
                                    query(call, observer=""), valid])
        self.assertEqual(fact(batch[0])["relation"], "must")
        for other in batch[1:3]:
            self.assertNotEqual(other.answer, batch[0].answer)

    def test_cached_neighbors_never_truncate_late_visits(self):
        text = ("class Board { static void paint() { Object a = new Object(), b = new Object(), c = a; "
                "show(a,b); for (int i = 0; i < 32; i++) { if (i == 31) { c = b; } "
                "show(a,c); " + "show(a,a); " * 17 + "} } }")
        items = []
        for call in ("show(a,b)", "show(a,c)"):
            start = text.index(call)
            items.append(Request(FILE, start, start+len(call), "object_paths",
                                 dict(scope="arguments", entry="paint", observer="show")))
        answers = Inspector({FILE:text}).decide_many(items)
        self.assertEqual(answers,[Inspector({FILE:text}).decide(q) for q in items])
        self.assertEqual([fact(a)["relation"] for a in answers],["distinct","may"])
        self.assertEqual(len(fact(answers[1])["observations"]),32)

    def test_same_entry_different_files(self):
        a = query("show(a,c)")
        b = Request("Next.java",a.start,a.end,a.fact,a.contract)
        sources = {**BOARD,"Next.java":BOARD[FILE].replace("Board", "Table").replace("c = b;", "c = a;")}
        actual = Inspector(sources).decide_many([a,b,a,b])
        self.assertEqual([fact(x)["relation"] for x in actual],["may","must","may","must"])
