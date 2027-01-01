"""Hand-counted truth tables for classroom palette switches."""
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select
from tests.test_review_contract import record


FACT = "boolean_contract"
A, B = ["input", 0], ["input", 1]
PARAMS = dict(inputs="parameters", expected=["and", A, B], relation="truth")
COLUMNS = dict(inputs="columns", nulls="possible", expected=A, relation="truth")
PY = "def paint(a, b):\n    return @\n"
JAVA = "class Paint { static boolean draw(boolean a, boolean b) { return @; } }"
SQL = "SELECT @ FROM palette"


def ask(path, template, expr, opts):
    source = template.replace("@", expr)
    start = len(template.partition("@")[0].encode())
    request = Request(path, start, start + len(expr.encode()), FACT, opts)
    return Inspector({path: source}).decide(request)


class BooleanContract(TestCase):
    def check(self, decision, comparison, counts):
        fact = decision.answer["facts"][FACT]
        self.assertEqual(fact["comparison"], comparison)
        self.assertEqual((fact["rows"], fact["different"], fact["whereChanged"]), counts)

    def test_python_equivalent_rewrite(self):
        self.check(ask("paint.py", PY, "not (not a or not b)", PARAMS), "absent", (4, 0, 0))

    def test_java_disagreement_on_mixed_inputs(self):
        self.check(ask("Paint.java", JAVA, "b || a", PARAMS), "present", (4, 2, 2))

    def test_sql_null_changes_truth_without_changing_admission(self):
        for relation, expected in (("truth", "present"), ("where", "absent")):
            options = dict(COLUMNS, relation=relation)
            self.check(ask("paint.sql", SQL, "ink IS TRUE", options), expected, (3, 1, 0))
        binary = dict(COLUMNS, nulls="absent")
        self.check(ask("paint.sql", SQL, "ink IS TRUE", binary), "absent", (2, 0, 0))

    def test_sql_first_read_order_and_null_admission(self):
        options = dict(COLUMNS, expected=["or", ["is", A, None], B], relation="where")
        self.check(ask("paint.sql", SQL, "zinc IS NULL OR amber", options), "absent", (9, 0, 0))
        options = dict(COLUMNS, expected=["constant", None], relation="where")
        self.check(ask("paint.sql", SQL, "ink IS NULL", options), "present", (3, 3, 1))

    def test_invalid_tree_and_language_options(self):
        for change in (dict(expected=["and", A]), dict(expected=["input", True]),
                       dict(expected=["constant", None]), dict(relation="where"),
                       dict(nulls="possible")):
            with self.subTest(change=change):
                result = ask("paint.py", PY, "a and b", dict(PARAMS, **change))
                self.assertEqual(result.reason.value, "invalid_input")

    def test_queue_keeps_differences_and_unknown_calls(self):
        for expr, comparison in (("a and b", "absent"), ("a or b", "present"),
                                 ("a and tint(b)", "unknown")):
            with self.subTest(expr=expr):
                path = "paint.py"
                source = PY.replace("@", expr)
                result = ask(path, PY, expr, PARAMS)
                self.assertEqual(result.answer["facts"][FACT]["comparison"], comparison)
                page = review(None, {path: source.encode()}, [record(path, source, expr)],
                              whole_match=True, facts=FACT, contract=PARAMS)
                self.assertEqual(bool(select(page, "boolean-contract")[0]), comparison != "absent")

    def test_replay_rejects_incomplete_operands_and_rewritten_tallies(self):
        from copy import deepcopy
        from jstring.shape_schema import digest
        expr,path = "a and b","paint.py"
        src = PY.replace("@",expr)
        data = review(None,{path:src.encode()},[record(path,src,expr)],whole_match=True,facts=FACT,contract=PARAMS)
        self.assertFalse(select(data,"boolean-contract")[0])
        for change in ("total","formula","role","arity","expected","position","literal"):
            edited = deepcopy(data)
            fact = edited["items"][0]["after"]["facts"][FACT]
            if change=="total":
                fact.update(different=True)
            elif change=="formula":
                fact["actual"][0] = "or"
            elif change=="role":
                fact["reads"].pop()
            elif change=="arity":
                fact["inputCount"] = 1
            elif change=="expected":
                fact["policy"]["expected"] = ["constant", False]
            elif change=="position":
                fact["declarations"].reverse()
            else:
                fact["actual"][1] = ["input",False]
            fact["evidenceTag"] = digest({k:v for k,v in fact.items() if k!="evidenceTag"})
            self.assertTrue(select(edited,"boolean-contract")[0],change)

    def test_first_different_combination_and_summary(self):
        import json
        from jstring.review_context import context_json
        expr,path = "a or b","paint.py"
        src = PY.replace("@",expr)
        data = review(None,{path:src.encode()},[record(path,src,expr)],whole_match=True,facts=FACT,contract=PARAMS)
        brief = json.loads(context_json(data,queue="boolean-contract"))["items"][0]["after"]["facts"][FACT]
        self.assertEqual((brief["added"],brief["removed"],brief["firstDifference"]),(2,0,1))
        self.assertNotIn("actual",brief)
        self.assertNotIn("policy",brief)

    def test_unavailable_input_and_excessive_depth(self):
        options = dict(PARAMS,expected=["input",3])
        self.assertEqual(ask("paint.py",PY,"a and b",options).reason.value,"unsupported")
        form = ["input",1]
        for _ in range(70):
            form = ["not",form]
        self.assertEqual(ask("paint.py",PY,"a and b",dict(PARAMS,expected=form)).reason.value,"invalid_input")
