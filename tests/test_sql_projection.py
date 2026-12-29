"""Hand-written, inert projection examples. No SQL driver or catalog."""
import json
import unittest

from jstring import Inspector
from jstring.dataflow import DataFlow
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


_FILE = "Drawing.sql"

# @...@ marks the selected node. [[...]] marks the independently expected
# complete projection term. Markers are stripped before parsing.
_BOUND = (
    ("SELECT y, [[x AS horizontal]] FROM tile ORDER BY y, @2@ DESC NULLS LAST;", "order", "ordinal", 2),
    ("SELECT [[width]], height FROM tile GROUP BY 2, @1@;", "group", "ordinal", 1),
    ("SELECT x AS edge, [[y AS edge]] FROM tile ORDER BY @2@;", "order", "ordinal", 2),
    ("SELECT [[8 AS intensity]] FROM palette ORDER BY @01@ ASC;", "order", "ordinal", 1),
    ("SELECT [[w AS Height]], h FROM tile ORDER BY @HEIGHT@;", "order", "alias", 1),
    ("SELECT h, [[w horizontal]] FROM tile ORDER BY @horizontal@;", "order", "alias", 2),
    ("SELECT p.w, [[p.h]] FROM art.tile AS p ORDER BY @h@;", "order", "alias", 2),
    ('SELECT [[w AS "X"]], h AS x FROM tile ORDER BY @"X"@;', "order", "alias", 1),
    ('SELECT w AS "X", [[h AS x]] FROM tile ORDER BY @X@;', "order", "alias", 2),
    ('SELECT [[1 AS "2"]], 2 AS t FROM board ORDER BY @"2"@;', "order", "alias", 1),
    ('SELECT [[1 AS "group"]] FROM panels ORDER BY @"group"@;', "order", "alias", 1),
    ('SELECT [["Label"]] FROM panels ORDER BY @"Label"@;', "order", "alias", 1),
    ('-- 排版\nSELECT 2 AS w,\n [[5 AS "宽 度"]]\nFROM grid ORDER BY @"宽 度"@;', "order", "alias", 2),
    ("SELECT [[width /* measured */ AS size]] FROM board ORDER BY @size@;", "order", "alias", 1),
    ("SELECT [[w AS h]] FROM (SELECT 1 AS w, 2 AS h) AS cell ORDER BY @h@;", "order", "alias", 1),
    ("SELECT [[w AS size]] FROM (SELECT 1 AS w) p GROUP BY @size@;", "group", "alias", 1),
    ("SELECT [[2 AS size]] FROM (VALUES (1), (3)) AS p(w) GROUP BY @size@;", "group", "alias", 1),
    ("SELECT [[1 AS size]] FROM (SELECT 2 AS size) AS p(w) GROUP BY @size@;", "group", "alias", 1),
    ("WITH p AS (SELECT 2 AS w) SELECT [[w AS size]] FROM p GROUP BY @size@;", "group", "alias", 1),
    ("SELECT x FROM (SELECT [[h AS x]] FROM tile ORDER BY @x@) p ORDER BY x;", "order", "alias", 1),
    ("SELECT [[x]] FROM (SELECT h AS x FROM tile ORDER BY x) p ORDER BY @x@;", "order", "alias", 1),
    ("SELECT 2 AS x FROM tile ORDER BY x;\nSELECT [[w AS x]] FROM grid ORDER BY @x@;", "order", "alias", 1),
    ("SELECT [[w + h AS span]] FROM tile ORDER BY @span@;", "order", "alias", 1),
    ("SELECT hue, [[COUNT(*) AS total]] FROM palette GROUP BY hue ORDER BY @total@;", "order", "alias", 2),
    ("SELECT [[w]], h FROM tile WHERE h > 0 GROUP BY @1@, h ORDER BY w;", "group", "ordinal", 1),
)

_UNBOUND = (
    "SELECT x, y FROM tile ORDER BY @0@;",
    "SELECT x, y FROM tile GROUP BY @3@;",
    "SELECT x FROM tile ORDER BY @-1@;",
    "SELECT x FROM tile ORDER BY @+1@;",
    "SELECT x FROM tile ORDER BY @1.0@;",
    "SELECT x FROM tile ORDER BY @0x1@;",
    "SELECT x FROM tile ORDER BY @1@DESC;",
    "SELECT x FROM tile ORDER BY @1@ + 2;",
    "SELECT x FROM tile ORDER BY @1@::integer;",
    "SELECT x FROM tile ORDER BY @'1'@;",
    "SELECT x FROM tile ORDER BY @$1@;",
    "SELECT x FROM tile ORDER BY (@x@);",
    "SELECT x FROM tile ORDER BY @x DESC@;",
    "SELECT x FROM tile ORDER BY x @DESC@;",
    "SELECT x FROM tile ORDER BY count(@x@);",
    "SELECT x FROM tile ORDER BY tile.@x@;",
    "SELECT x FROM tile ORDER BY @tile.x@;",
    "SELECT @x@ FROM tile ORDER BY x;",
    "SELECT x FROM tile WHERE x = @1@ ORDER BY 1;",
    "SELECT x AS y FROM tile ORDER BY @x@;",
    "SELECT h AS x, w AS X FROM tile ORDER BY @x@;",
    'SELECT x, y AS "x" FROM tile ORDER BY @X@;',
    'SELECT w AS "Heading" FROM tile ORDER BY @heading@;',
    'SELECT w AS heading FROM tile ORDER BY @"Heading"@;',
    "SELECT 1 AS `name` FROM tile ORDER BY @`name`@;",
    "SELECT w AS size FROM tile GROUP BY @size@;",
    "SELECT w AS size FROM tile AS t(w) GROUP BY @size@;",
    "SELECT w AS size FROM (SELECT 1 AS w, 2 AS size) p GROUP BY @size@;",
    "SELECT w AS size FROM (VALUES (1, 2)) p(w, size) GROUP BY @size@;",
    "WITH p AS (SELECT 2 AS size) SELECT 1 AS size FROM p GROUP BY @size@;",
    "SELECT w AS size FROM (SELECT 1 AS w) p GROUP BY @w@;",
    "SELECT * FROM tile ORDER BY @1@;",
    "SELECT t.*, 1 AS size FROM tile t ORDER BY @size@;",
    "SELECT 1 AS size FROM generate_series(1,3) g ORDER BY @1@;",
    "SELECT h FROM tile UNION SELECT w FROM tile ORDER BY @1@;",
    "SELECT 1 AS slot FROM tile ORDER BY slot; SELECT h FROM grid ORDER BY @slot@;",
    "SELECT w AS outer_size FROM (SELECT h AS w FROM tile ORDER BY @outer_size@) p;",
    "SELECT 1 AS " + "s" * 64 + " FROM tile ORDER BY @" + "s" * 64 + "@;",
    "SELECT " + ", ".join(["w"] * 129) + " FROM tile ORDER BY @1@;",
    " " * 65536 + "SELECT x FROM tile ORDER BY @1@;",
)


def _range(prefix, token):
    start = len(prefix.encode())
    return dict(line=prefix.count("\n") + 1, byteOffset=dict(start=start, end=start + len(token.encode())))


def _prepare(marked):
    prefix, token, tail = marked.replace("[[", "").replace("]]", "").split("@")
    site = _range(prefix, token)
    target = None
    if "[[" in marked:
        left, rest = marked.replace("@", "").split("[[")
        target = dict(file=_FILE, **_range(left, rest.split("]]")[0]))
    view = Inspector({_FILE: prefix + token + tail})
    ev = view.evaluator
    at = site["byteOffset"]
    node = ev.exact_node(_FILE, at["start"], at["end"])
    if node is None:
        raise AssertionError("this test requires an exact syntax node")
    unit = view._unit(enclosing(node), "sql")
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    return (flow, _FILE, node, unit), site, target


class ProjectionTests(unittest.TestCase):
    def test_complete_terms_and_byte_ranges(self):
        from jstring.sql_projection import describe

        for i, (source, clause, via, ordinal) in enumerate(_BOUND):
            with self.subTest(i=i):
                args, site, target = _prepare(source)
                answer = describe(*args)
                self.assertIs(answer["complete"], True, answer)
                self.assertEqual(answer["reasons"], [])
                self.assertEqual(answer["kind"], "sql-projection")
                self.assertEqual({k: answer[k] for k in site}, site)
                self.assertEqual(answer["projection"], target)
                self.assertIs(type(answer["ordinal"]), int)
                self.assertEqual((answer["clause"], answer["via"], answer["ordinal"]), (clause, via, ordinal))

    def test_unknown_keeps_selected_range_only(self):
        from jstring.sql_projection import describe

        for i, source in enumerate(_UNBOUND):
            with self.subTest(i=i):
                args, site, _ = _prepare(source)
                answer = describe(*args)
                self.assertIs(answer["complete"], False, answer)
                self.assertTrue(answer["reasons"])
                self.assertEqual(answer["kind"], "sql-projection")
                self.assertEqual({k: answer[k] for k in site}, site)
                self.assertIsNone(answer.get("projection"))
                self.assertIsNone(answer.get("ordinal"))

    def test_snapshot_and_detached_output(self):
        from jstring.sql_projection import describe

        source = "SELECT 98461 AS layout_sample FROM swatch ORDER BY @layout_sample@;"
        args, _, _ = _prepare(source)
        stale, _, _ = _prepare(source)
        for invalid in (args[:2] + stale[2:], (*args[:2], stale[2], args[3]),
                        (args[0], "Other.sql", *args[2:]), (*args[:3], None)):
            self.assertFalse(describe(*invalid)["complete"])
        answer = describe(*args)
        self.assertTrue(answer["complete"])
        for text in ("98461", "layout_sample", "swatch"):
            self.assertNotIn(text, json.dumps(answer))
        answer["projection"]["byteOffset"].clear()
        self.assertTrue(describe(*args)["projection"]["byteOffset"])
