from unittest import TestCase

from tests.test_sql_lineage import ask, view


class ProjectionReferences(TestCase):
    def test_window_inputs_and_outer_order(self):
        sql = ("SELECT row_number() OVER (PARTITION BY i.tone ORDER BY p.red DESC NULLS LAST, i.seq) AS n, "
               "lag(i.shade, 1, p.blue) OVER (ORDER BY p.red) AS prior "
               "FROM ink i JOIN paper p ON i.code=p.code ORDER BY i.other")
        self.assertEqual(view(sql)[2], [
            ("n", {("ink", "tone"), ("paper", "red"), ("ink", "seq")}),
            ("prior", {("ink", "shade"), ("paper", "blue"), ("paper", "red")})])

    def test_window_aggregate_filter_and_frame(self):
        sql = ("WITH p AS (SELECT w AS weight, id AS tag, seq, use_it FROM paint) "
               "SELECT SUM(weight) FILTER (WHERE use_it IS NOT NULL) OVER "
               "(PARTITION BY tag ORDER BY seq ROWS BETWEEN 2 PRECEDING AND CURRENT ROW) AS total FROM p")
        self.assertEqual(view(sql)[2], [("total", {("paint", name) for name in ("w", "id", "seq", "use_it")})])

    def test_explicit_references_only(self):
        sql = ("SELECT count(*) AS n, count(DISTINCT ink) AS colors, "
               "count(*) FILTER (WHERE hue > 3) AS dark, "
               "CURRENT_TIMESTAMP AS clock_value, rank() OVER (ORDER BY ink) AS level_no FROM palette")
        self.assertEqual(view(sql)[2], [("n", set()), ("colors", {("palette", "ink")}),
            ("dark", {("palette", "hue")}), ("clock_value", set()), ("level_no", {("palette", "ink")})])

    def test_ordinary_cast_and_concatenation(self):
        sql = ("INSERT INTO page SELECT p.tint::text, CAST(p.seq AS INTEGER), "
               "p.tint || '-' || coalesce(p.label, 'plain') AS caption, "
               "p.ink IS NOT NULL AS drawn FROM palette p")
        self.assertEqual(view(sql)[2], [
            ("tint", {("palette", "tint")}), ("seq", {("palette", "seq")}),
            ("caption", {("palette", "tint"), ("palette", "label")}), ("drawn", {("palette", "ink")})])

    def test_unknown_scope_and_operators(self):
        for sql in ("SELECT a ## b AS t FROM paint", "SELECT blend(*) AS c FROM ink",
                    "SELECT count(p.*) AS c FROM ink p",
                    "SELECT max(x) OVER w AS n FROM ink WINDOW w AS (ORDER BY id)",
                    "SELECT row_number() OVER (ORDER BY x) AS n FROM ink, paint",
                    "SELECT sum(x) OVER (PARTITION BY z.ink) AS n FROM paint",
                    "SELECT (SELECT COUNT(*) OVER () FROM ink) AS n FROM paper"):
            with self.subTest(sql=sql):
                self.assertNotEqual(ask(sql)["reason"], "solved")
