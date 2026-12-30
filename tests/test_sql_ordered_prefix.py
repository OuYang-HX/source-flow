"""Only relation keys and integer predicate shapes. No query execution."""
import json
from itertools import product
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Reason, Request
from jstring.review import review
from jstring.review_context import context_json

FACT = "sql_indexes"
MODE = {"access": "ordered-prefix"}
DDL = "CREATE TABLE paper(shade INT NOT NULL, edge INT NOT NULL, layer INT NOT NULL); "
INDEX = "CREATE INDEX ink ON paper (shade,edge); "
READ = "SELECT * FROM paper WHERE "


def request(source, target="paper", option=MODE):
    start = source.encode().rindex(target.encode())
    return Request("p.sql", start, start+len(target.encode()), FACT, option)


def draw(where, *, indexes=INDEX, ddl=DDL, select=READ):
    src = ddl+indexes+select+where+";"
    return Inspector({"p.sql": src}).decide(request(src))


class OrderedPrefix(TestCase):
    def check(self, text, prefixes, **kwargs):
        d = draw(text, **kwargs)
        self.assertEqual(d.reason, Reason.SOLVED, d.diagnostics)
        fact = d.answer["facts"][FACT]
        self.assertEqual(fact["prefixes"], prefixes)
        self.assertEqual(fact["comparison"], "empty" if not prefixes else
                         "covered" if all(prefixes) else "uncovered")
        self.assertEqual([max(row, default=0) for row in fact["candidates"]], prefixes)
        self.assertTrue(fact["assumptions"])
        return fact

    def test_leading_order_nontrivial_range_and_reversed_operands(self):
        self.check("shade>=3 AND 3>=shade AND edge=4", [2])
        self.check("2<shade AND shade<=3 AND edge=5", [2])
        self.check("shade>3 AND edge=4", [1])
        self.check("edge=4", [0])
        self.check("shade=2 OR edge=4", [1, 0])
        self.check("edge=9", [0], indexes="")
        self.check("edge=9", [1], indexes="CREATE UNIQUE INDEX rim ON paper(edge DESC); ")
        self.check("shADe=9 AND edGe=5 AND Layer<9", [3],
                   indexes=INDEX+"CREATE INDEX second_ink ON paper (Edge, Shade, Layer); ")

    def test_empty_and_full_domain(self):
        self.check("shade > 2147483647", [])
        self.check("shade < 2 AND shade > 1", [])
        self.check("shade <= 2147483647", [0])
        self.check("shade >= 2147483647 AND edge=1", [2])
        self.check("(shade=4 AND shade=2) OR layer=7", [0])
        self.check("4 < shade AND 3 >= shade", [])
        self.assertEqual(draw("shade=2147483648").reason, Reason.UNSUPPORTED)

    def test_ordered_distribution_and_precedence(self):
        self.check("(shade=5 OR edge<4) AND (layer=2 OR edge=6)", [1, 2, 0])
        self.check("shade=3 OR layer=2 AND edge=4", [1, 0])
        self.check("(shade=3 OR layer=2) AND edge=4", [2, 0])

    def test_small_domain_crosscheck(self):
        # Witnesses for all intervals around 1 and 2. Include two values
        # below the lower cut and two above the upper cut.
        ops = {"=": int.__eq__, "<": int.__lt__, "<=": int.__le__, ">": int.__gt__, ">=": int.__ge__}
        for a, b in product(ops, repeat=2):
            allowed = [v for v in range(-2, 6) if ops[a](v, 1) and ops[b](v, 2)]
            expected = [] if not allowed else [2 if len(allowed) == 1 else 1]
            self.check(f"shade{a}1 AND shade{b}2 AND edge=3", expected)

    def test_reject_other_dialects_and_hidden_relations(self):
        for changes in (dict(select=READ.replace("*", "q.*")), dict(select=READ.replace("*", "paper.*")),
                        dict(select=READ.replace("*", "edge")), dict(select=READ.replace("paper", "other paper")),
                        dict(ddl=DDL.replace("shade INT NOT NULL", "shade INT PRIMARY KEY")),
                        dict(ddl=DDL.replace("edge INT NOT NULL", "edge INT")),
                        dict(ddl=DDL.replace("layer INT", "layer INTEGER UNIQUE")),
                        dict(indexes=INDEX+INDEX), dict(indexes=INDEX.replace("edge", "shade")),
                        dict(indexes=INDEX.replace("shade", "unknown_name")),
                        dict(indexes=INDEX.replace("paper", "tile")),
                        dict(indexes=INDEX.replace("ink", "PAPER"))):
            with self.subTest(changes=changes):
                self.assertNotEqual(draw("shade=7", **changes).reason, Reason.SOLVED)
        for where in ("shade=1 ORDER BY edge", "shade+edge=5", "ink=4", "shade=NULL",
                      "shade=5 AND edge=layer", "shade=0x10", "shade=1OR edge=2", "NOT shade=1"):
            with self.subTest(where=where):
                self.assertNotEqual(draw(where).reason, Reason.SOLVED)

    def test_budget_and_contract_types(self):
        many = " AND ".join(["(shade=2 OR edge=1)"]*6)
        decision = draw(many)
        self.assertEqual(decision.reason, Reason.EXHAUSTED, decision.diagnostics)
        self.assertEqual(decision.answer["facts"][FACT]["prefixes"], [])
        source = DDL+INDEX+READ+"edge=8;"
        view = Inspector({"p.sql": source})
        for option in ({"access": 1}, {"access": "other"}, dict(MODE, rows=8)):
            self.assertEqual(view.decide(request(source, option=option)).reason, Reason.INVALID_INPUT)
        self.assertEqual(view.decide(request(source, target="ink")).reason, Reason.UNSUPPORTED)
        with patch("jstring.sql_ordered_prefix._indexes", side_effect=ValueError("unexpected")):
            with self.assertRaisesRegex(ValueError, "unexpected"):
                view.decide(request(source))

    def test_snapshot_and_report_boundaries(self):
        left = DDL+INDEX+"\n"+READ+"edge=777777;"
        right = left.replace("shade,edge", "edge,shade")
        q = request(left)
        prior = Inspector({q.file: left})
        current = prior.updated({q.file: right})
        items = [v.decide(q).answer["facts"][FACT] for v in (prior, current, prior)]
        self.assertEqual([v["prefixes"] for v in items], [[0], [1], [0]])
        items[0]["evidence"][0]["byteOffset"].clear()
        self.assertTrue(items[2]["evidence"][0]["byteOffset"])
        row = dict(ruleId="drawing", file=q.file, text="paper",
                   range=dict(byteOffset=dict(start=q.start, end=q.end)))
        report = review({q.file: left.encode()}, {q.file: right.encode()}, [row],
                        before_records=[row], facts=FACT, contract=MODE, whole_match=True)
        self.assertEqual(report["summary"]["needsReview"], 1)
        page = context_json(report)
        self.assertNotIn(b"777777", page)
        item, = json.loads(page)["items"]
        self.assertEqual([item[s]["facts"][FACT]["comparison"] for s in ("before", "after")],
                         ["uncovered", "covered"])

    def test_unmapped_sql_line_keeps_both_sides(self):
        left = DDL+INDEX+READ+"edge=777777;"
        right = left.replace("shade,edge", "edge,shade")
        q = request(left)
        row = dict(ruleId="drawing", file=q.file, text="paper",
                   range=dict(byteOffset=dict(start=q.start, end=q.end)))
        report = review({q.file: left.encode()}, {q.file: right.encode()}, [row],
                        before_records=[row], facts=FACT, contract=MODE, whole_match=True)
        self.assertEqual(report["summary"], dict(total=2, needsReview=2, byStatus={"unpaired": 2}))
        states = {item[s]["facts"][FACT]["comparison"] for item in report["items"]
                  for s in ("after", "before") if s in item}
        self.assertEqual(states, {"covered", "uncovered"})

    def test_legacy_ddl_still_excludes_queries(self):
        base = DDL+INDEX
        files = {"p.sql": base}
        view = Inspector(files)
        i = base.index("paper")
        q = Request("p.sql", i, i+5, FACT)
        self.assertEqual(view.decide(q).answer["facts"][FACT]["count"], 1)
        changed = view.updated({"p.sql": base+READ+"shade=1;"})
        self.assertFalse(changed.decide(q).answer["facts"][FACT]["complete"])
