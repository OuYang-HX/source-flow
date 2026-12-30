"""Independent grading checks for Java invocation-order development exercises."""
import copy
import unittest

from evaluation.quality import invocation_order as exercises


class InvocationOrderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        queries, labels = exercises.freeze()
        cls.inventory = exercises.inventory(queries, labels)
        cls.cases = {q["key"]: (q, y) for q, y in zip(queries, labels, strict=True)}

    def pick(self, name, focus="expression"):
        return self.cases[name + "/" + focus]

    @staticmethod
    def answer(q, label):
        site = {k: q[k] for k in ("file", "line", "byteOffset")}
        rows = [dict(row, complete=True, reasons=[]) for row in label["contexts"]]
        flag = label["mode"] in {"hit", "stop"}
        fact = dict(**site, contexts=rows, complete=flag, reasons=[] if flag else ["open"])
        return copy.deepcopy(dict(**site, language="java", facts=dict(allocation_contexts=fact)))

    def test_registered_inputs_and_labels(self):
        self.assertEqual(self.inventory["inputs"], "5f117a531bc2d62cef3f0ae1a2df08f921592ab3f793b94e4ad9ab49ea1cc672")
        self.assertEqual(self.inventory["labels"], "e2194ca0c2863656172fcd815cf7040b55b7a7d121ae75ce4ea68e42c194fa10")
        self.assertEqual(self.inventory["snapshots"], 72)
        self.assertEqual(self.inventory["requests"], 216)
        results = dict(hit="exact", stop="skipped", open="protected", absent="protected", mixed="known-subset")
        for q, y in self.cases.values():
            self.assertEqual(exercises.grade(q, y, self.answer(q, y)), results[y["mode"]], q["key"])

    def test_independent_arithmetic_and_order(self):
        for case, values in (("actual-fresh/post-read", (4, 5, 23)),
                             ("actual-alias/compound", (7, 14, 35)),
                             ("actual-class/wrap", (2147483647, -2147483648, -7)),
                             ("promotion/negative", (1, -1, 8))):
            actual = [self.pick(case, focus)[1]["contexts"][0]["value"]
                      for focus in ("first", "second", "expression")]
            self.assertEqual(tuple(actual), values)

    def test_paths_are_inner_to_outer(self):
        q, y = self.pick("relay/static-out")
        calls = y["contexts"][0]["calls"]
        self.assertEqual([c["file"] for c in calls], ["ink/Guide.java", "ink/Page.java"])
        reply = self.answer(q, y)
        rows = reply["facts"]["allocation_contexts"]["contexts"]
        rows[0]["calls"].reverse()
        self.assertEqual(exercises.grade(q, y, reply), "wrong-chain")
        q, y = self.pick("incoming/identical")
        reply = self.answer(q, y)
        rows = reply["facts"]["allocation_contexts"]["contexts"]
        rows.reverse()
        self.assertEqual(exercises.grade(q, y, reply), "exact")
        rows[0] = rows[1]
        self.assertEqual(exercises.grade(q, y, reply), "duplicate")
        rows.pop()
        self.assertEqual(exercises.grade(q, y, reply), "missing")

    def test_stopping_before_and_after_the_call_differs(self):
        for key in ("receiver/null-factory", "order/quotient", "guard/nested-negative"):
            q, y = self.pick(key)
            reply = self.answer(q, y)
            fact = reply["facts"]["allocation_contexts"]
            fact["contexts"][0].update(mayReach=True, value=26)
            self.assertEqual(exercises.grade(q, y, reply), "wrong-reach")
            fact.update(complete=False, reasons=["incomplete"], contexts=[])
            self.assertEqual(exercises.grade(q, y, reply), "protected")
        for key in ("order/following", "receiver/static-null"):
            self.assertEqual(self.pick(key)[1]["contexts"][0]["value"], 26)

    def test_open_and_mixed_require_abstention(self):
        for key in ("guard/mutable-input", "incoming/open-parameter"):
            q, y = self.pick(key)
            reply = self.answer(q, y)
            reply["facts"]["allocation_contexts"].update(complete=True, reasons=[])
            self.assertEqual(exercises.grade(q, y, reply), "overclaim")
        q, y = self.pick("incoming/open-receiver")
        reply = self.answer(q, y)
        reply["facts"]["allocation_contexts"]["contexts"].clear()
        self.assertEqual(exercises.grade(q, y, reply), "unknown")

    def test_value_and_span_validation(self):
        q, y = self.pick("promotion/negative", "first")
        reply = self.answer(q, y)
        reply["facts"]["allocation_contexts"]["contexts"][0]["value"] = True
        self.assertEqual(exercises.grade(q, y, reply), "wrong-value")
        reply = self.answer(q, y)
        reply["facts"]["allocation_contexts"]["line"] += 1
        self.assertEqual(exercises.grade(q, y, reply), "schema")
        with self.assertRaises(ValueError):
            exercises.grade(q, self.pick("promotion/negative", "second")[1], reply)
