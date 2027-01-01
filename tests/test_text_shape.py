from itertools import product
from unittest import TestCase

from jstring import Inspector, Request
from jstring.text_shape import count
from jstring.review_context import context_json
from jstring.review import review
from jstring.review_queue import select
from tests.test_handle_protocol import FILE, OPTIONS, source
from tests.test_review_contract import record


SRC = """def combine(a, b): return a + b
def panel(day, off):
    if off: return "none"
    x = "o"
    y = "~~~ink"
    if day:
        x = "~"
        y = "~o~ink"
    draw(combine(x, y))
"""
SPAN = "combine(x, y)"
SHAPE = dict(region="interior", symbol="~", minimum=2)


def ask(src=SRC, needle=SPAN, **opts):
    data = src.encode()
    pos = data.rindex(needle.encode())
    return Inspector({FILE: data}).decide(Request(FILE, pos, pos + len(needle.encode()),
                                                   "text_shape", dict(SHAPE, **opts))).to_dict()


def report(src, needle=SPAN, *, before=None, handle=False, options=None):
    def hits(body):
        return [record(FILE, body, needle, start=body.rindex(needle))]
    return review({FILE: before.encode()} if before else None, {FILE: src.encode()}, hits(src),
                  captures="X", before_records=hits(before) if before else None,
                  facts="handle_state" if handle else "text_shape", contract=options or (OPTIONS if handle else SHAPE))


class Shape(TestCase):
    def test_edges_do_not_overlap_internal_runs(self):
        for n in range(7):
            for row in product("~色", repeat=n):
                text = "".join(row)
                content = [i for i, c in enumerate(text) if c != "~"]
                expected = [row.count("~"), min(content, default=n), n - 1 - max(content, default=-1),
                            sum(c == "~" and any(x < i for x in content) and any(x > i for x in content)
                                for i, c in enumerate(text))]
                self.assertEqual([count(text, "~", k) for k in ("any", "leading", "trailing", "interior")],
                                 expected, text)

    def test_input_rows_value_vs_reach_vs_shape(self):
        row = ask()["answer"]["facts"]["text_shape"]
        self.assertEqual((row["matching"], row["other"], row["excluded"]), ([0], [1], [2, 3]))
        self.assertEqual([(p["changesValue"], p["changesReach"], p["changesMatch"]) for p in row["parameters"]],
                         [(True, False, True), (False, True, False)])
        self.assertNotIn("ink", str(row))
        self.assertNotIn("groups", row)
        fixed = ask(region="any")["answer"]["facts"]["text_shape"]
        self.assertEqual(fixed["matching"], [0, 1])
        self.assertFalse(any(p["changesMatch"] for p in fixed["parameters"]))
        self.assertEqual(ask(region="leading")["answer"]["facts"]["text_shape"]["matching"], [1])

    def test_refusal_and_unicode(self):
        for opts in (dict(minimum=True), dict(minimum=0), dict(minimum=1025), dict(symbol=""),
                     dict(symbol="xy"), dict(symbol=1), dict(symbol="\ud800"), dict(region="start")):
            self.assertEqual(ask(**opts)["reason"], "invalid_input")
        row = ask(SRC.replace("~", "花"), symbol="花")["answer"]["facts"]["text_shape"]
        self.assertEqual(row["matching"], [0])
        unknown = SRC.replace("x = \"o\"", "x = lookup(day)")
        self.assertEqual(ask(unknown)["reason"], "unsupported")
        self.assertTrue(select(report(unknown), "text-shape")[0])


class ObservationPages(TestCase):
    def test_text_review_both_sides(self):
        no = SRC.replace("~~~", "~")
        for after, before, kept in ((no, None, 0), (SRC, None, 1), (no, SRC, 1), (no, no, 0)):
            data = report(after, before=before)
            self.assertEqual(len(select(data, "text-shape")[0]), kept)
        data = report(no)
        facts = data["items"][0]["after"]["facts"]["text_shape"]
        for field, value in (("other", []), ("excluded", []), ("inputs", 2), ("symbol", ""),
                             ("parameters", []), ("evidence", []), ("comparison", "unreachable")):
            prior = facts[field]
            facts[field] = value
            self.assertTrue(select(data, "text-shape")[0], field)
            facts[field] = prior
        context = context_json(report(SRC), queue="text-shape")
        self.assertIn(b'"changesMatch":[0]', context)
        self.assertNotIn(b"ink", context)

    def test_handle_negative_replay(self):
        no = source("x = newpen(1); y = x; x = newpen(2); rub(y); draw(x)")
        yes = no.replace("rub(y)", "rub(x)")
        loss = no.replace("y = x; ", "").replace("    y = x\n", "").replace("    rub(y)\n", "")
        for now, old, kept in ((no, None, 0), (yes, None, 1), (no, yes, 1), (no, no, 0)):
            data = report(now, "draw(x)", before=old, handle=True)
            self.assertEqual(len(select(data, "handle-state")[0]), kept)
        data = report(loss, "draw(x)", handle=True, options=dict(OPTIONS, model="lost-reference"))
        self.assertTrue(select(data, "handle-state")[0])
        f = data["items"][0]["after"]["facts"]["handle_state"]
        f["comparison"] = "absent"
        self.assertTrue(select(data, "handle-state")[0])
        f["events"] = [e for e in f["events"] if e["role"] != "lost"]
        self.assertTrue(select(data, "handle-state")[0])
        data = report(no, "draw(x)", handle=True)
        f = data["items"][0]["after"]["facts"]["handle_state"]
        for key, value in (("events", []), ("selectedHandle", 0), ("handles", [])):
            prior = f[key]
            f[key] = value
            self.assertTrue(select(data, "handle-state")[0])
            f[key] = prior


class GoTerminal(TestCase):
    def test_value_before_a_destination_outside_the_fragment(self):
        base = 'package p\nfunc sketch(day bool) {\n    a := "ink"\n    if day { a = "~ink" }\n    tint(a)\n}\n'
        options = dict(SHAPE, region="leading", minimum=1)

        def decide(src, point="a", sibling="", legacy=False):
            files = {"Sheet.go": src}
            if sibling:
                files["More.go"] = "package p\n" + sibling
            start = src.rindex(point)
            query = ("argument_sources", dict(boundary="function", choices="composed-text")) if legacy else (
                "text_shape", options)
            return Inspector(files).decide(Request("Sheet.go", start, start + len(point), *query)).to_dict()

        self.assertEqual(decide(base)["answer"]["facts"]["text_shape"]["matching"], [1])
        self.assertEqual(decide(base, legacy=True)["reason"], "unsupported")
        self.assertEqual(decide(base + "func tint(v string) {}\n")["reason"], "solved")
        for other in ("func tint(v bool) {}", "var tint string", "type tint string", "const tint = 1",
                      "func tint(v string) {}\nfunc tint(v string) {}"):
            self.assertEqual(decide(base, sibling=other)["reason"], "unsupported")
        for replacement in ("len(a)", "tint(a, a)", "print(a)", "init(a)", "string(a)"):
            self.assertEqual(decide(base.replace("tint(a)", replacement))["reason"], "unsupported")
        self.assertEqual(decide(base.replace("tint(a)", "tint(other(a))"), "other(a)")["reason"], "unsupported")
