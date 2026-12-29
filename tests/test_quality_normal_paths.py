"""Frozen geometry and simulated public replies only. No dependency on the engine."""
from collections import Counter
from copy import deepcopy
import unittest

from tree_sitter import Language, Parser
import tree_sitter_javascript
import tree_sitter_python
import tree_sitter_typescript

from evaluation.quality import normal_paths as oracle


def response(case, verdict="unknown", assumptions=()):
    return dict(complete=verdict != "unknown", verdict=verdict,
                byteOffset=dict(start=case.span[0], end=case.span[1]),
                reasons=["not established"] if verdict == "unknown" else [],
                assumptions=list(assumptions))


def simulated(case):
    if case.label in {"both", "exception"}:
        return response(case)
    conditional = case.label.startswith("normal-")
    return response(case, "always-" + case.label.removeprefix("normal-"),
                    ["normal evaluation"] if conditional else [])


class NormalPathTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = oracle.corpus()
        cls.by_label = {case.label: case for case in cls.cases}

    def test_independent_denominators_and_fingerprint(self):
        self.assertEqual(oracle.digest(self.cases), oracle.FROZEN)
        self.assertEqual(len(self.cases), 302)
        self.assertEqual(len({c.model for c in self.cases}), 87)
        self.assertEqual(len({c.source for c in self.cases}), 152)
        self.assertEqual(Counter(c.label for c in self.cases), {
            "true": 77, "false": 84, "normal-true": 18, "normal-false": 20,
            "both": 57, "exception": 46,
        })
        self.assertEqual(Counter(c.file.split(".")[-1] for c in self.cases),
                         {"py": 77, "js": 75, "ts": 75, "tsx": 75})

    def test_complete_conditions_are_exact_source_nodes(self):
        grammars = {"js": tree_sitter_javascript.language, "py": tree_sitter_python.language,
                    "ts": tree_sitter_typescript.language_typescript,
                    "tsx": tree_sitter_typescript.language_tsx}
        parsers = {ext: Parser(Language(language())) for ext, language in grammars.items()}
        for case in self.cases:
            with self.subTest(key=case.key):
                ext = case.file.split(".")[-1]
                tree = parsers[ext].parse(case.source.encode()).root_node
                self.assertFalse(tree.has_error)
                node = tree.descendant_for_byte_range(*case.span)
                self.assertEqual(node.byte_range, case.span)
                if ext != "py":
                    node = node.parent
                    self.assertEqual(node.type, "parenthesized_expression")
                self.assertEqual(node.parent.type, "if_statement")
                self.assertEqual(node.parent.child_by_field_name("condition"), node)

    def test_direction_and_conditions_are_independent(self):
        case = self.by_label["normal-true"]
        self.assertEqual(oracle.grade(case, simulated(case)), "normal")
        self.assertEqual(oracle.grade(case, response(case, "always-true")), "missing-assumption")
        self.assertEqual(oracle.grade(case, response(case, "always-true", ["stronger"])),
                         "missing-assumption")
        self.assertEqual(oracle.grade(case, response(case, "always-false", ["normal evaluation"])), "wrong")
        self.assertEqual(oracle.grade(case, response(case, "always-true",
                                                    ["normal evaluation", "stronger"])), "narrowed")
        case = self.by_label["false"]
        self.assertEqual(oracle.grade(case, response(case)), "unknown")
        self.assertEqual(oracle.grade(case, response(case, "always-false", ["normal evaluation"])),
                         "narrowed")

    def test_vacuity_and_two_normal_witnesses_arent_certainties(self):
        for label, expected in (("exception", "vacuous"), ("both", "overclaim")):
            case = self.by_label[label]
            self.assertEqual(oracle.grade(case, response(case)), "abstained")
            for answer in ("always-true", "always-false"):
                self.assertEqual(oracle.grade(case, response(case, answer, ["normal evaluation"])), expected)
        self.assertEqual(oracle.classify("FTX"), "both")
        self.assertEqual(oracle.classify("XXXX"), "exception")
        with self.assertRaises(ValueError):
            oracle.classify("")

    def test_positions_missing_duplicate_and_malformed_responses(self):
        case = self.cases[0]
        item = dict(key=case.key, response=simulated(case))
        packet = dict(sha256=oracle.FROZEN, records=[item])
        self.assertEqual(oracle.score(packet)["totals"], {"exact": 1, "missing": 301})
        item["response"]["byteOffset"]["end"] -= 1
        self.assertEqual(oracle.score(packet)["totals"]["misaligned"], 1)
        packet["records"].append(deepcopy(item))
        with self.assertRaises(ValueError):
            oracle.score(packet)
        for field, value in (("complete", 1), ("assumptions", None), ("reasons", ["partial"]),
                             ("verdict", "unknown")):
            self.assertEqual(oracle.grade(case, dict(simulated(case), **{field: value})), "malformed")

    def test_mock_observations_and_replay_keep_all_positions(self):
        catalog = {(c.file, c.source, c.span): c for c in self.cases}

        class Stub:
            def __init__(self, files):
                (self.file, self.text), = files.items()

            def at(self, file, start, end, *, facts):
                case = catalog[(file, self.text, (start, end))]
                return {"facts": {facts: simulated(case)}}

        report = oracle.evaluate(Stub)
        self.assertEqual(report["totals"], {"exact": 161, "normal": 38, "abstained": 103})
        self.assertEqual(report, oracle.score(report))

    def test_mutation_on_repeat_and_exceptions_do_not_disappear(self):
        class Unstable:
            def __init__(self, files):
                self.reply = {}

            def at(self, file, start, end, *, facts):
                if file.endswith(".py"):
                    raise ValueError("synthetic failure")
                self.reply["value"] = not self.reply.get("value", False)
                return {"facts": {facts: self.reply}}

        report = oracle.evaluate(Unstable)
        self.assertEqual(report["totals"], {"unstable": 225, "error": 77})


if __name__ == "__main__":
    unittest.main()
