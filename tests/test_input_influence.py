"""Compare grouped observations, including disconnected arrival sets."""
from itertools import product
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Request, return_text
from jstring.input_influence import _compare
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_review_contract import record


FILE = "tile.py"
FACT = "input_influence"
Q = "input-influence"
SRC = """def card(a, b):
    label = "ground"
    if a:
        label = "flower"
        if not b: return "end"
    else:
        if b: return "end"
    draw(label)
"""
OTHER = """def card(a, b):
    label = "ground"
    if b: label = "flower"
    draw(label)
"""


def req(src=SRC, point="label", file=FILE, **options):
    start = src.encode().rindex(point.encode())
    return Request(file, start, start + len(point.encode()), FACT,
                   dict(dict(mask=1, model="text"), **options))


def answer(src=SRC, point="label", file=FILE, **options):
    return Inspector({file: src}).decide(req(src, point, file, **options)).to_dict()


def fact(*args, **options):
    return answer(*args, **options)["answer"]["facts"][FACT]


def page(source, old=None, **options):
    def hits(src):
        return [record(FILE, src, "label")]
    return review({FILE: old.encode()} if old else None, {FILE: source.encode()}, hits(source),
                  before_records=hits(old) if old else None, captures="X", facts=FACT,
                  contract=dict(dict(mask=1, model="text"), **options))


class Influence(TestCase):
    def test_disconnected_rows_and_exits(self):
        for mask in (1, 2):
            result = fact(mask=mask)
            self.assertEqual((result["comparison"], result["reached"]), ("reach-only", 2))
        both = fact(mask=3)
        self.assertEqual((both["comparison"], both["changesReach"]), ("changes", True))
        self.assertEqual(both["changeWitness"], [0, 3])
        self.assertEqual(fact(model="length", mask=3)["comparison"], "reach-only")
        self.assertEqual(fact(OTHER)["comparison"], "stable")
        self.assertEqual(fact(OTHER, mask=2)["comparison"], "changes")

    def test_compare_all_partial_tables(self):
        for rows in product((None, 0, 1), repeat=4):
            for mask in (1, 2, 3):
                pairs = [(x, y) for x in range(4) for y in range(4) if not (x ^ y) & ~mask]
                changes = [(a, b) for a, b in pairs if None not in (rows[a], rows[b]) and rows[a] != rows[b]]
                exits = [(a, b) for a, b in pairs if rows[a] is not None and rows[b] is None]
                reached, change, reach = _compare(rows, 2, mask)
                self.assertEqual(reached, 4 - rows.count(None))
                for result, expected in ((change, changes), (reach, exits)):
                    self.assertEqual(bool(result), bool(expected))
                    if result:
                        self.assertIn(tuple((r % 2) * 2 + r // 2 for r in result), expected)

    def test_symbol_and_text_do_not_leak_in_batch(self):
        shape = dict(symbol="f", minimum=1, region="leading")
        reqs = [req(OTHER, model=m, mask=2) for m in ("text", "length")]
        reqs += [req(OTHER, model="symbol", mask=2, **shape)]
        reqs.append(Request(FILE, reqs[0].start, reqs[0].end, "text_shape", shape))
        with patch.object(return_text, "describe", wraps=return_text.describe) as calls:
            data = Inspector({FILE: OTHER}).decide_many(reqs)
            self.assertEqual(calls.call_count, 1)
        self.assertEqual([r.answer["facts"][q.fact]["comparison"] for q, r in zip(reqs, data)],
                         ["changes", "stable", "changes", "present"])
        data[0].answer["facts"][FACT]["evidence"].clear()
        self.assertTrue(data[1].answer["facts"][FACT]["evidence"])
        self.assertNotIn("flower", str([r.to_dict() for r in data]))

    def test_truth_and_null_rows(self):
        expr = "a and b or b"
        py = f"def decide(a,b): return {expr}"
        self.assertEqual(fact(py, expr, model="boolean")["comparison"], "stable")
        self.assertEqual(fact(py, expr, model="boolean", mask=2)["changeWitness"], [0, 1])
        expr = "a OR (b AND NOT b)"
        sql = f"SELECT {expr} FROM canvas;"
        opts = dict(model="sql-boolean", mask=2)
        for nulls, expected in (("absent", "stable"), ("possible", "changes")):
            result = fact(sql, expr, "art.sql", nulls=nulls, **opts)
            self.assertEqual(result["comparison"], expected)
            if nulls == "possible":
                self.assertEqual(result["changeWitness"], [0, 2])

    def test_reject_bad_contracts_or_unmodeled_values(self):
        for opts in (dict(mask=-1), dict(mask=False), dict(mask=0), dict(mask=256),
                     dict(model="anything"), dict(model="sql-boolean"), dict(model="symbol"),
                     dict(nulls="absent")):
            self.assertEqual(answer(**opts)["reason"], "invalid_input")
        self.assertEqual(answer(mask=4)["reason"], "unsupported")
        self.assertEqual(answer(SRC.replace('"ground"', "missing(a)"))["reason"], "unsupported")

    def test_only_defer_verified_stability(self):
        self.assertFalse(select(page(OTHER), Q)[0])
        for data in (page(OTHER, SRC), page(SRC), page(OTHER, mask=2), page(OTHER, mask=4)):
            self.assertTrue(select(data, Q)[0])
        current = page(OTHER)
        f = current["items"][0]["after"]["facts"][FACT]
        for name, value in (("point", None), ("evidence", []), ("radices", [3, 2]),
                            ("rows", 10), ("changesReach", True), ("changeWitness", [0, 1])):
            before = f.get(name)
            f[name] = value
            self.assertTrue(select(current, Q)[0])
            f[name] = before
        self.assertIn(b'"changesReach":true', context_json(page(SRC), queue=Q))
        self.assertNotIn(b'flower', context_json(page(OTHER, mask=2), queue=Q))
