"""Frozen context geometry and independent scoring controls."""
from collections import Counter
from importlib import import_module
import unittest

from tree_sitter import Language, Parser

from evaluation.quality.context_oracle import (
    Site, _proofs, _reference, chain_score, corpus, examples, fingerprint,
)


def example(name, extension="java"):
    return next(case for case in examples(extension) if case.name == name)


def position(site):
    return {"file": site.file, "byteOffset": {"start": site.start, "end": site.end}}


def report(case):
    rows = []
    for chain, value in case.expected:
        row = {"calls": list(map(position, chain)), "complete": True, "reasons": [],
               "mayReach": value is not None}
        if value is not None:
            row["value"] = value
        rows.append(row)
    return {"scope": "snapshot-direct", "complete": not case.boundary,
            "reasons": [case.boundary] if case.boundary else [],
            "byteOffset": position(case.seed)["byteOffset"], "contexts": rows}


class ContextOracleTests(unittest.TestCase):
    def test_frozen_input_and_hand_labels(self):
        cases = corpus()
        self.assertEqual(fingerprint(cases),
                         "e33a9d741bb19be936b32201c19d8d2155a5ae345ac15aedfd54616321af56ba")
        self.assertEqual(len(cases), 159)
        self.assertEqual(sum(not c.boundary for c in cases), 122)
        self.assertEqual(Counter(type(v).__name__ for c in cases for _, v in c.expected),
                         {"int": 230, "bool": 18, "NoneType": 30})
        self.assertEqual(sum(len(c.uncertain) for c in cases), 27)
        self.assertEqual(sum(len(c.unrelated) for c in cases), 13)
        for c in cases:
            chains = [key for key, _ in c.expected] + list(c.uncertain) + list(c.unrelated)
            self.assertEqual(len(chains), len(set(chains)))

    def test_exact_grammar_nodes_and_argument_chain_positions(self):
        parsers = {}
        aliases = {"rs": "rust", "js": "javascript", "ts": "typescript",
                   "tsx": "typescript", "ets": "arkts", "py": "python"}
        for c in corpus():
            ext = c.extension
            with self.subTest(name=c.name, extension=ext):
                if ext not in parsers:
                    module = import_module("tree_sitter_" + aliases.get(ext, ext))
                    name = {"ts": "language_typescript", "tsx": "language_tsx"}.get(ext, "language")
                    parsers[ext] = Parser(Language(getattr(module, name)()))
                roots = {path: parsers[ext].parse(source.encode()).root_node
                         for path, source in c.sources.items()}
                self.assertFalse(any(t.has_error for t in roots.values()))
                file, start, end = c.seed
                seed = roots[file].descendant_for_byte_range(start, end)
                self.assertEqual((seed.type, seed.byte_range), ("identifier", (start, end)))
                for chain in (*dict(c.expected), *c.uncertain, *c.unrelated):
                    for file, start, end in chain:
                        call = roots[file].descendant_for_byte_range(start, end)
                        self.assertIn(call.type, {"method_invocation", "call", "call_expression"})
                        self.assertEqual(call.byte_range, (start, end))

    def test_correlation_and_chain_order(self):
        c = example("three_levels", "py")
        (chain, value), (_, other) = c.expected
        self.assertEqual([c.sources[f].encode()[a:b] for f, a, b in chain],
                         [b"size(right, left)", b"row(top + 1, side + 2)", b"frame(1, 3)"])
        self.assertEqual((value, other), (52, 46))
        self.assertEqual([v for _, v in example("ordered_pair").expected], [14, 41])

    def test_same_values_do_not_erase_provenance(self):
        c = example("same_value")
        _, proofs, partial = _proofs(report(c), c.seed)
        self.assertEqual(len(proofs), 2)
        self.assertEqual(len(set(proofs.values())), 1)
        proofs.pop(next(iter(proofs)))
        self.assertEqual(chain_score(c, proofs, partial)["reachableMissing"], 1)

    def test_boolean_and_integer_values_are_distinct(self):
        c = example("boolean_result")
        result = report(c)
        result["contexts"][0]["value"] = 1
        _, proofs, partial = _proofs(result, c.seed)
        self.assertEqual(chain_score(c, proofs, partial)["reachableWrong"], 1)

    def test_no_value_can_escape_from_an_early_exit_or_unknown(self):
        c = example("early_exit")
        result = report(c)
        _, proofs, partial = _proofs(result, c.seed)
        self.assertEqual(chain_score(c, proofs, partial)["excludedCorrect"], 1)
        result["contexts"][0]["value"] = 0
        with self.assertRaises(ValueError):
            _proofs(result, c.seed)
        item = example("open_chain")
        result = report(item)
        result["contexts"].append({"calls": list(map(position, item.uncertain[0])),
                                   "complete": False, "mayReach": None, "reasons": ["missing"]})
        complete, proofs, partial = _proofs(result, item.seed)
        self.assertFalse(complete)
        self.assertEqual(proofs, _reference(item))
        self.assertEqual(partial, set(item.uncertain))
        result["contexts"][-1]["value"] = 30
        with self.assertRaises(ValueError):
            _proofs(result, item.seed)

    def test_decoys_uncertain_and_out_of_scope_are_separate(self):
        for name, bucket, expected in (("overload", "unrelated", "unrelatedClaims"),
                                       ("cycle", "uncertain", "uncertainClaims")):
            c = example(name)
            proofs = _reference(c)
            proofs[getattr(c, bucket)[0]] = ("int", 2)
            proofs[(Site("other.java", 1, 2),)] = ("int", 1)
            stats = chain_score(c, proofs, set())
            self.assertEqual((stats[expected], stats["outside"]), (1, 1))


if __name__ == "__main__":
    unittest.main()
