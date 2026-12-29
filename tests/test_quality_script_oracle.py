"""Protocol invariants and scoring tests independent of either guard implementation."""
from collections import Counter
from copy import deepcopy
import unittest

from evaluation.quality import script_oracle as oracle


def _answer(label):
    verdict, counts = {
        "true": ("always-true", (1, 0, 0)),
        "false": ("always-false", (0, 1, 0)),
        "excluded": ("unreachable", (0, 0, 1)),
    }[label]
    return dict(complete=True, reasons=[], verdict=verdict, inputs=1,
                counts=dict(zip(("true", "false", "excluded"), counts, strict=True)))


def _unknown():
    return dict(complete=False, verdict="unknown", reasons=["outside model"])


class ScriptOracleTests(unittest.TestCase):
    def test_frozen_queries_and_labels(self):
        queries, labels = oracle.fixtures()
        self.assertEqual(oracle._digest(queries), "9bd668d208423b21691381cf4acf6cd317161376a85160775459df697351a9cd")
        self.assertEqual(oracle._digest(labels), "db8efd3f5be471c9ed0345419996f9407a30ec23f7cea75abf19207e00c92921")
        self.assertEqual(len(set(map(tuple, queries))), 326)
        self.assertEqual(Counter(r["panel"] for r in labels), dict(closed=248, open=53, outside=17, environment=8))
        self.assertEqual(Counter(r["label"] for r in labels if r["panel"] == "closed"),
                         dict(true=116, false=112, excluded=20))

    def test_complete_condition_fields_in_all_languages(self):
        from jstring import Inspector
        queries, labels = oracle.fixtures()
        for (file, source, start, end), item in zip(queries, labels, strict=True):
            view = Inspector({file: source})
            node = view.evaluator.exact_node(file, start, end)
            self.assertIsNotNone(node)
            self.assertEqual(node.parent.type, "if_statement")
            self.assertEqual(node.parent.child_by_field_name("condition"), node)
            self.assertEqual(node.text, source.encode()[start:end])
            self.assertEqual(file.split(".")[-1], item["language"])
            self.assertEqual(view.evaluator.root_of(file).type, "module" if file.endswith(".py") else "program")

    def test_one_input_and_all_three_counts_required(self):
        item = dict(panel="closed", label="true")
        answer = _answer("true")
        self.assertEqual(oracle.classify(answer, item), "correct")
        for changes in (dict(inputs=0), dict(inputs=True), dict(inputs=2), dict(counts={}),
                        dict(counts={"true": 1}), dict(counts=dict(true=1, false=1, excluded=0)),
                        dict(counts=dict(true=0, false=0, excluded=0)),
                        dict(counts=dict(true=1, false=-1, excluded=1)),
                        dict(counts=dict(true=True, false=0, excluded=0)),
                        dict(counts=dict(true=1, false=0, excluded=0, extra=0))):
            self.assertEqual(oracle.classify(dict(answer, **changes), item), "malformed")
        self.assertEqual(oracle.classify(dict(answer, verdict="always-false"), item), "wrong")
        self.assertEqual(oracle.classify(dict(answer, counts=_answer("excluded")["counts"]), item), "wrong")

    def test_unreachable_and_unknown_are_distinct(self):
        item = dict(panel="closed", label="excluded")
        self.assertEqual(oracle.classify(_answer("excluded"), item), "correct")
        self.assertEqual(oracle.classify(_answer("false"), item), "wrong")
        self.assertEqual(oracle.classify(_unknown(), item), "miss")
        item = dict(panel="open", label="unknown")
        self.assertEqual(oracle.classify(_unknown(), item), "unknown")
        for label in ("true", "false", "excluded"):
            self.assertEqual(oracle.classify(_answer(label), item), "overclaim")
        self.assertEqual(oracle.classify(dict(_unknown(), counts={}), item), "malformed")

    def test_standard_global_and_extension_results_are_not_closed_credit(self):
        item = dict(panel="environment", label="false")
        self.assertEqual(oracle.classify(_answer("false"), item), "unscoped")
        assumed = dict(_answer("false"), assumptions=["ordinary global environment"])
        self.assertEqual(oracle.classify(assumed, item), "conditionalCorrect")
        self.assertEqual(oracle.classify(assumed, dict(panel="closed", label="true")), "conditionalWrong")
        self.assertEqual(oracle.classify(assumed, dict(panel="open", label="unknown")), "overclaim")
        outside = dict(panel="outside", label="true")
        self.assertEqual(oracle.classify(_unknown(), outside), "unknown")
        self.assertEqual(oracle.classify(_answer("true"), outside), "correct")

    def test_score_rejects_relabeling_reordering_and_unmatched_predictions(self):
        queries, labels = oracle.fixtures()
        answers = [_unknown() for _ in queries]
        result = dict(inputSha256=oracle._digest(queries), predictionSha256=oracle._digest(answers), answers=answers)
        table = oracle.score(queries, labels, result)["scores"]
        self.assertEqual(table["closed"]["total"], dict(queries=248, miss=248))
        self.assertEqual(table["open"]["total"], dict(queries=53, unknown=53))
        changed = deepcopy(labels)
        changed[0]["label"] = "false"
        self.assertNotEqual(changed, labels)
        for q, l, r in ((queries[::-1], labels, result), (queries, changed, result),
                        (queries, labels, dict(result, predictionSha256="invalid")),
                        (queries, labels, dict(result, inputSha256="invalid")),
                        (queries, labels, dict(result, answers=answers[:-1],
                                              predictionSha256=oracle._digest(answers[:-1])))):
            with self.assertRaises(ValueError):
                oracle.score(q, l, r)


if __name__ == "__main__":
    unittest.main()
