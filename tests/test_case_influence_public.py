"""SQL drawing observations through the public batch and review interfaces."""

from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select
from tests.test_review_contract import record


_FILE = "palette.sql"
_FACT = "input_influence"
_MODELS = ("sql-text", "sql-length", "sql-structure")
_PLAIN = "CASE WHEN warm THEN '蓝' ELSE '灰' END"
_SECOND = "CASE WHEN warm AND NOT warm THEN '蓝' WHEN cool THEN '墨' ELSE '灰' END"
_UNSUPPORTED = ("CASE WHEN warm THEN '蓝' END", "CASE WHEN tint(warm) THEN '蓝' ELSE '灰' END")


def _options(model, mask=1, nulls="absent"):
    options = dict(model=model, mask=mask, nulls=nulls)
    if model == "sql-structure":
        options.update(check="dfa", alphabet="蓝", initial=0, accepting="01",
                       transitions=[[1, 0], [0, 1]])
    return options


def _batch(expr, *options):
    source = f"SELECT {expr} FROM panel;"
    start = source.encode().index(b"CASE")
    requests = [Request(_FILE, start, start + len(expr.encode()), _FACT, spec) for spec in options]
    return Inspector({_FILE: source}).decide_many(requests)


def _facts(expr, *options):
    return [row.answer["facts"][_FACT] for row in _batch(expr, *options)]


class CaseInfluencePublicTest(TestCase):
    def test_three_observations_of_equal_length_text(self):
        text, length, pattern = _facts(_PLAIN, *map(_options, _MODELS))
        self.assertEqual([f["comparison"] for f in (text, length, pattern)],
                         ["changes", "stable", "changes"])
        self.assertEqual([f["changeWitness"] for f in (text, length, pattern)],
                         [[0, 1], None, [0, 1]])

    def test_only_null_changes_the_color(self):
        expr = "CASE WHEN warm OR NOT warm THEN '蓝' ELSE '灰' END"
        for model in ("sql-text", "sql-structure"):
            plain, nullable = _facts(expr, _options(model), _options(model, nulls="possible"))
            self.assertEqual((plain["comparison"], plain["rows"]), ("stable", 2))
            self.assertEqual((nullable["comparison"], nullable["rows"]), ("changes", 3))
            self.assertEqual(nullable["changeWitness"], [0, 2])

    def test_first_matching_arm_and_column_order(self):
        expr = "CASE WHEN warm THEN '蓝' WHEN warm AND cool THEN '墨' ELSE '灰' END"
        first, second = _facts(expr, _options("sql-text"), _options("sql-text", 2))
        self.assertEqual((first["inputOrder"], first["witnessOrder"]), ("columns", "last-fastest"))
        self.assertEqual((first["selected"], first["changeWitness"]), ([0], [0, 2]))
        self.assertEqual(second["comparison"], "stable")
        first, second = _facts(_SECOND, _options("sql-text", 1, "possible"),
                               _options("sql-text", 2, "possible"))
        self.assertEqual((first["comparison"], first["radices"]), ("stable", [3, 3]))
        self.assertEqual((second["selected"], second["changeWitness"]), ([1], [0, 1]))

    def test_bad_contracts_and_unknown_cases(self):
        bad = [dict(model="sql-text", mask=1), _options("sql-length", 0),
               _options("sql-text", nulls="maybe"),
               dict(_options("sql-structure"), transitions=[[True, 0], [0, 1]])]
        for decision in _batch(_PLAIN, *bad):
            self.assertEqual(decision.reason.value, "invalid_input")
        for expr in _UNSUPPORTED:
            for fact in _facts(expr, *map(_options, _MODELS)):
                self.assertEqual(fact["comparison"], "unknown")
                self.assertFalse(fact["complete"])

    def test_queue_defers_only_verified_stability(self):
        for model in _MODELS:
            for expr in (_SECOND, _PLAIN, *_UNSUPPORTED):
                with self.subTest(model=model, expr=expr):
                    source = f"SELECT {expr} FROM panel;"
                    report = review(None, {_FILE: source.encode()}, [record(_FILE, source, expr)],
                                    captures="X", facts=_FACT, contract=_options(model))
                    pending, counts = select(report, "input-influence")
                    stable = expr == _SECOND or (expr == _PLAIN and model == "sql-length")
                    self.assertEqual((len(pending), counts["deferred"]), (int(not stable), int(stable)))
