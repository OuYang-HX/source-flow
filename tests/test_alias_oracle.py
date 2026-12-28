"""Compare source-level alias facts with four concrete UI states per example."""
from itertools import combinations, product
import unittest

from jstring import Inspector


# Exhaust the Cartesian product in a fixed order instead of sampling branches.
_BRANCHES = {
    "copy": "b = a",
    "identity": "b = same(a)",
    "left": "b = left",
    "right": "b = right",
    "fresh_b": "b = {}",
    "fresh_a": "a = {}",
    "restore": "a = {}\n        b = mirror",
    "read": "a = tabs[1]",
    "store": "group[0] = a",
    "replace": "tabs[0] = right",
}


def _source(index, yes, no):
    return f"""def render_{index}(first, second):
    left = {{}}
    right = {{}}
    tabs = [left, right]
    group = tabs
    if first:
        a = left
    else:
        a = right
    mirror = same(a)
    b = right
    if second:
        {_BRANCHES[yes]}
    else:
        {_BRANCHES[no]}
    before = group[0]
    tabs[0] = b
    current = group[0]
    current["width"] = 8
    return current"""


def _state(first, second, yes, no):
    """Use ordinary identity tokens and a list. No evaluation of the generated text."""
    left, right = object(), object()
    tabs = [left, right]
    a = mirror = left if first else right
    b = right
    choice = yes if second else no
    if choice in {"copy", "identity"}:
        b = a
    elif choice == "left":
        b = left
    elif choice == "right":
        b = right
    elif choice == "fresh_b":
        b = object()
    elif choice == "fresh_a":
        a = object()
    elif choice == "restore":
        a, b = object(), mirror
    elif choice == "read":
        a = tabs[1]
    elif choice == "store":
        tabs[0] = a
    elif choice == "replace":
        tabs[0] = right
    else:
        raise AssertionError(choice)
    before = tabs[0]
    tabs[0] = b
    return dict(first=first, second=second, left=left, right=right, tabs=tabs, group=tabs,
                a=a, mirror=mirror, b=b, before=before, current=tabs[0])


class TestAliasOracle(unittest.TestCase):
    def test_two_independent_ui_choices(self):
        cases = list(product(_BRANCHES, repeat=2))
        source = "def same(row):\n    return row\n\n"
        queries = []
        for i, (yes, no) in enumerate(cases):
            snippet = _source(i, yes, no)
            queries.append((len(source), len(source) + len(snippet)))  # ASCII byte offsets
            source += snippet + "\n\n"
        results = Inspector({"ui.py": source}).at_many("ui.py", queries, facts="aliases")
        for (yes, no), result in zip(cases, results, strict=True):
            with self.subTest(yes=yes, no=no):
                facts = result["facts"]["aliases"]
                self.assertTrue(facts["complete"], facts["reasons"])
                paths = [_state(x, y, yes, no) for x, y in product((False, True), repeat=2)]
                names = {item["id"]: item["name"] for item in facts["variables"]}
                self.assertCountEqual(names.values(), paths[0].keys())
                pairs = {frozenset((names[p["left"]], names[p["right"]])): p["relation"]
                         for p in facts["pairs"]}
                self.assertEqual(len(pairs), len(facts["pairs"]))
                self.assertTrue(all(len(pair) == 2 for pair in pairs))
                for left, right in combinations(paths[0], 2):
                    relation = pairs.get(frozenset((left, right)))
                    shared = [s[left] is s[right] for s in paths]
                    if any(shared):
                        self.assertIn(relation, {"may", "must"}, (left, right, shared))
                    if relation == "must":
                        self.assertTrue(all(shared), (left, right, shared))
                # Same possible targets in both cases, different correlations.
                ab = pairs.get(frozenset(("a", "b")))
                if {yes, no} <= {"copy", "identity"}:
                    self.assertEqual(ab, "must")
                if {yes, no} == {"left", "right"}:
                    self.assertEqual(ab, "may")
                event, = [e for e in facts["mutations"] if names[e["via"]] == "current"]
                affected = {names[i] for i in event["affected"]}
                for state in paths:
                    touched = {name for name, value in state.items() if value is state["current"]}
                    self.assertLessEqual(touched, affected)
                for change in facts["mutations"]:
                    if names[change["via"]] in {"tabs", "group"}:
                        self.assertLessEqual({"tabs", "group"}, {names[i] for i in change["affected"]})
