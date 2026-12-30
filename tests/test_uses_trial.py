"""Independent classroom tests of scope, scoring and first-read evidence."""
from copy import deepcopy
import unittest

from tree_sitter import Parser

from evaluation.cwe.suite import SuiteCase, Member
from evaluation.quality import uses_trial as trial
from jstring.languages import grammar


def _panel(body, *, balanced=True):
    source = ("class Grid {\n void bad() {\n" + body + "\n }\n"
              + (" void good1() { int y=1; }\n" if balanced else "") + "}\n").encode()
    tree = Parser(grammar("java")).parse(source).root_node
    spans = sorted((*n.child_by_field_name("name").byte_range, "initializer")
                   for n in trial.lint._walk(tree) if n.type == "variable_declarator")
    case = SuiteCase(11, 563, (Member("CWE563_Layout__grid_01.java", (3,)),))
    queries = {}
    row, old = trial._sard_case(Parser(grammar("java")), case, [(tree, spans)], queries)
    return row, queries, old


def _query():
    source = "class Grid {int paint() {int x=1; x+=2; return x;}}"
    a, b = source.index("x=1"), source.index("x+=")
    key = {}
    trial._add(key, source, dict(form="initializer", line=1, span=[a, a + 1]))
    trial._add(key, source, dict(form="assignment", line=1, span=[b, b + 1]))
    return key, a, b


class UsesTrial(unittest.TestCase):
    def test_only_closed_local_methods_and_exact_rebasing(self):
        row, queries, old = _panel("int x=1; /* other context */ x++;")
        self.assertEqual((old["badHit"], old["goodHit"], old["sites"]), (1, 1, 2))
        self.assertFalse(trial._needs_lint([row]))
        source = queries[row["sites"][0]["query"]]
        self.assertNotIn("bad", source["source"])
        self.assertNotIn("context", source["source"])
        self.assertEqual(source["source"].encode()[slice(*source["span"])], b"x")
        self.assertEqual(row["sites"][0]["line"], 3)

    def test_every_unsupported_method_stays_out_in_full(self):
        for body in ("int x=1; plot(x);", "int x = width;", "int x = 1 / 0;",
                     "int x=1; int[] xs={x};", "int x=1; area.points=x;"):
            with self.subTest(body=body):
                row, queries, old = _panel(body)
                self.assertEqual(len(queries), 1)
                self.assertTrue(trial._needs_lint([row]))
                self.assertTrue(all("excluded" in s for s in row["sites"] if s["entry"] == "bad"))
                self.assertEqual(old["badHit"], 1)

    def test_unpaired_case_does_not_become_a_negative(self):
        row, queries, old = _panel("int x=1;", balanced=False)
        self.assertEqual(old["unpairedCases"], 1)
        self.assertEqual(queries, {})
        self.assertEqual(trial._queues([row], {})["raw"]["matrix"]["reviews"], 0)
        self.assertEqual(trial._lines([row], {})["annotations"], {"outside-positive": 1})

    def test_ambiguous_line_and_unanchored_mark(self):
        row, queries, _ = _panel("int x=0; int z=1;")
        row["annotated"].append([0, 8])
        self.assertTrue(trial._needs_lint([row]))
        grades = {key: dict(status="never") for key in queries}
        lines = trial._lines([row], grades)
        self.assertEqual(lines["annotations"], {"ambiguous": 1, "no-anchor": 1})
        self.assertEqual(lines["extraSites"], {"never": 1})
        self.assertEqual(trial._queues([row], grades)["never"]["matrix"]["tp"], 1)

    def test_queue_loss_unknown_and_no_site(self):
        rows = [dict(case=1, paired=True, entries=["bad", "good1"], sites=[
                    dict(query="a", entry="bad"), dict(query="a", entry="bad"),
                    dict(query="b", entry="good1")]),
                dict(case=2, paired=True, entries=["bad", "good1"], sites=[
                    dict(entry="good1", excluded="call-or-construction")])]
        grades = {"a": dict(status="must"), "b": dict(status="unknown")}
        scores = trial._queues(rows, grades)
        self.assertEqual(scores["retain"]["lost"], [1])
        self.assertEqual(scores["retain"]["unanchored"], [2])
        self.assertEqual(scores["retain"]["matrix"]["fp"], 2)
        self.assertEqual(scores["multi"]["lost"], [])
        self.assertEqual(scores["never"]["matrix"]["reviews"], 0)
        self.assertIsNone(scores["never"]["matrix"]["precision"])
        self.assertTrue(trial._keep("retain", "may", 1))

    def test_exact_first_read_and_repeated_order(self):
        queries, a, b = _query()
        root = Parser(grammar("java")).parse(next(iter(queries.values()))["source"].encode()).root_node
        first, second = queries
        self.assertEqual(trial._kind(root, queries[first]), "assignment")
        self.assertEqual(trial._kind(root, queries[second]), "update")
        data, _ = trial.predict(queries)
        reverse, _ = trial.predict(queries, reverse=True)
        self.assertEqual(trial.encode(data), trial.encode(reverse))
        support = data["results"]["ir,reaching"][first]
        expected = dict(status="must", definition=trial._point(1, a), definitionKind="assignment",
                        declaration=trial._point(1, a), firstUses=[trial._point(1, b)], stops=[])
        for name in trial.FACTS:
            observed = data["results"][name][first]
            score = trial._grade(name, queries[first], observed, support, expected)
            self.assertTrue(score["events"])
            if name == "local_uses":
                self.assertTrue(score["proof"])
            wrong = dict(expected, firstUses=[trial._point(1, a)])
            self.assertFalse(trial._grade(name, queries[first], observed, support, wrong)["events"])

    def test_inconsistent_ids_or_anchors_never_justify_a_drop(self):
        queries, _, _ = _query()
        key = next(iter(queries))
        data, _ = trial.predict(queries)
        support = data["results"]["ir,reaching"][key]
        q = queries[key]
        row = data["results"]["local_uses"][key]
        changed = deepcopy(row)
        changed["first"]["byteOffset"]["end"] += 1
        self.assertEqual(trial._grade("local_uses", q, changed, support)["status"], "unstable")
        changed["repeat"] = deepcopy(changed["first"])
        self.assertEqual(trial._grade("local_uses", q, changed, support)["status"], "wrong-anchor")
        for copy in row.values():
            copy["facts"]["local_uses"]["firstUses"][0]["slot"] += 1
        grade = trial._grade("local_uses", q, row, support)
        self.assertEqual(grade["status"], "invalid")
        self.assertTrue(trial._keep("retain", grade["status"], 1))

    def test_pmd_configuration_reuses_inputs_but_keeps_distinct_expectations(self):
        rows = [dict(case=k + 1, expected=k, sites=[dict(query="x")]) for k in (0, 1)]
        scores = trial._queues(rows, {"x": dict(status="never")}, lint_panel=True)
        self.assertEqual(scores["never"]["matrix"]["tp"], 1)
        self.assertEqual(scores["never"]["matrix"]["fp"], 1)
        self.assertEqual(sum(len(v[1]) for v in trial._EVENTS.values()), 12)
