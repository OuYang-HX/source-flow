"""Several independent questions about one drawing rule and one scan row."""

import json
from unittest import TestCase

from jstring import review_plan as plan
from tests.test_review_contract import record


FILE = "Panel.js"
CALL = 'draw("red", 2)'
FILES = {FILE: (CALL + ";\n").encode()}
X = dict(fact="syntax", capture="X")
Y = dict(fact="syntax", capture="Y")


def row():
    item = record(FILE, CALL, CALL)
    for name, literal in (("X", '"red"'), ("Y", "2")):
        part = record(FILE, CALL, literal)
        item["metaVariables"]["single"][name] = dict(text=literal, range=part["range"])
    return item


def schema(rule):
    return dict(fact="value_schema", capture="CALL", queue="value-schema",
                contract=dict(index=0, schema=rule))


def batch(questions, paired=False):
    item = row()
    item["metaVariables"]["single"]["CALL"] = dict(text=CALL, range=item["range"])
    return plan.review_rules(FILES if paired else None, FILES, [item],
                             before_records=[item] if paired else None,
                             plan={"paint": questions}, max_records=2)


class ReviewQuestions(TestCase):
    def test_paired_capture_routes_preserve_each_selection(self):
        result = batch([X, Y], paired=True)
        self.assertEqual((result["records"], result["queries"], result["summary"]["total"]),
                         (2, 4, 2))
        self.assertEqual(result["summary"]["byStatus"], {"unchanged": 2})
        self.assertEqual(len(result["groups"]), 2)
        for i, rule in enumerate((X, Y)):
            group = result["groups"][i]
            self.assertEqual((group["rules"], group["fact"], group["questionIndex"]),
                             (["paint"], "syntax", [i]))
            self.assertEqual(group["report"], batch(rule, paired=True)["groups"][0]["report"])

    def test_one_capture_separate_contracts_and_context_queues(self):
        questions = [schema({"type": "string"}), schema({"type": "integer"}),
                     schema({"$ref": "missing"})]
        result = batch(questions)
        self.assertEqual((result["records"], result["queries"]), (1, 3))
        groups = json.loads(plan.context_json(result))["groups"]
        pages = [json.loads(raw) for raw in plan.context_pages(result)]
        self.assertEqual((len(groups), len(pages)), (3, 3))
        for i, expected in enumerate(("absent", "present", "unknown")):
            group = result["groups"][i]
            item, = group["report"]["items"]
            self.assertEqual(item["after"]["facts"]["value_schema"]["comparison"], expected)
            for info in (group, groups[i], pages[i]["group"]):
                self.assertEqual((info["fact"], info["questionIndex"]), ("value_schema", [i]))
            for context in (groups[i]["context"], pages[i]["context"]):
                self.assertEqual(len(context["items"]), int(expected != "absent"))
                if context["items"]:
                    self.assertEqual(context["items"][0]["after"]["matchByteOffset"],
                                     dict(start=0,end=len(CALL)))

    def test_single_question_list_preserves_legacy_output(self):
        old, wrapped = batch(X), batch([X])
        self.assertNotIn("queries", old)
        self.assertNotIn("questionIndex", old["groups"][0])
        self.assertEqual(old, wrapped)
        self.assertEqual(plan.context_json(old), plan.context_json(wrapped))
        self.assertEqual(list(plan.context_pages(old)), list(plan.context_pages(wrapped)))

    def test_eight_distinct_questions_are_allowed(self):
        questions = [schema({"minLength": size}) for size in range(8)]
        result = batch(questions)
        self.assertEqual((result["queries"], result["summary"]["total"]), (8, 8))

    def test_invalid_lists_duplicates_and_missing_capture(self):
        for questions in ([], [schema({"minLength": i}) for i in range(9)],
                          [X, dict(X)], [X, dict(X, capture="$X")],
                          [Y, dict(X, capture="MISSING")]):
            with self.subTest(questions=questions), self.assertRaises(ValueError):
                batch(questions)

    def test_same_question_in_different_slots_across_rules(self):
        first = row()
        second = dict(row(), ruleId="frame")
        other = dict(match=True, fact="control")
        stats = {}
        result = plan.review_rules(None, FILES, [first, second],
                                   plan={"paint":[X, other], "frame":[other, Y]}, stats=stats)
        self.assertEqual((stats["records"], stats["queries"], stats["groups"]), (2,4,2))
        self.assertEqual([g["questionIndex"] for g in result["groups"]], [[0,1],[1,0]])
        self.assertEqual([g["rules"] for g in result["groups"]], [["paint","frame"]]*2)
        self.assertEqual(json.loads(plan.context_json(result))["queries"],4)
        self.assertTrue(all(json.loads(p)["queries"]==4 for p in plan.context_pages(result)))

    def test_count_mismatch_stays_when_the_marker_exists(self):
        from examples.strip_questions import example
        result = example()
        self.assertEqual((result["records"], result["queries"]), (2,4))
        first, second = [json.loads(p)["context"] for p in plan.context_pages(result)]
        self.assertFalse(first["items"])
        item, = second["items"]
        self.assertEqual(item["after"]["facts"]["sequence_boundary"]["relation"], "early")
