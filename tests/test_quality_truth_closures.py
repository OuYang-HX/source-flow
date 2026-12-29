"""Generator and witness checks only. These tests never predict or score an engine."""
from collections import Counter, defaultdict
import unittest

from evaluation.quality import truth_closures as panel


def snapshots():
    """Independent bit sets for successful true results and failed reads."""
    all_bits, u, v = 15, 12, 10
    nu, nv = all_bits ^ u, all_bits ^ v

    def word(truth, failed=0):
        if truth & failed:
            raise ValueError("a failed read cannot be a true result")
        return "".join("!" if failed & (1 << i) else "T" if truth & (1 << i) else "F" for i in range(4))

    yes, no, fail = word(all_bits), word(0), word(0, all_bits)
    return {
        "enable": (no, yes),
        "disable": (yes, no),
        "save-value": (yes, no),
        "conditional-flip": (yes, word(nv)),
        "parallel": (no, yes),
        "index-first": (no, yes),
        "index-last": (no, no),
        "saved-index": (word(all_bits ^ u ^ v), yes),
        "reference-first": (no, no),
        "reference-last": (no, yes),
        "duplicate-target": (yes, no),
        "chain": (no, yes),
        "later-local": (fail, word(nu)),
        "partial-local": (word(0, nu), yes),
        "remove-child": (yes, fail),
        "supply-child": (fail, no),
        "conditional-delete": (no, word(0, u)),
        "conditional-repair": (word(v, nv), word(u | v, nu & nv)),
        "reverse-error": (word(u, nu), word(nu, u)),
        "new-error": (no, fail),
        "protected-read": (word(u & v), no),
        "unrepaired-alias": (fail, fail),
        "either-write": (word(u ^ v), no),
        "partial-slot": (word(0, nu), word(0, nu)),
    }


class ClosurePanel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs, cls.labels = panel.corpus()
        cls.groups = defaultdict(dict)
        for query, row in zip(cls.inputs, cls.labels, strict=True):
            cls.groups[query["language"], row["case"]][row["stage"]] = query, row

    def test_frozen_positions(self):
        self.assertEqual(panel.prior._digest(self.inputs), panel.INPUTS)
        self.assertEqual(panel.prior._digest(self.labels), panel.LABELS)
        self.assertEqual(len({q["id"] for q in self.inputs}), 252)
        self.assertEqual(len({q["source"] for q in self.inputs}), 168)
        self.assertEqual(len({q["source"].encode()[slice(*q["span"])] for q in self.inputs}), 65)
        self.assertEqual(Counter(q["language"] for q in self.inputs), {k: 84 for k in panel.LANGUAGES})
        self.assertEqual(Counter(e["group"] for e in self.labels),
                         dict(closed=167, normal=34, mixed=26, abrupt=25))

    def test_snapshot_masks(self):
        expected = snapshots()
        for record in panel._TIMES:
            self.assertEqual((record.early, record.late), expected.pop(record.name))
        self.assertFalse(expected)

    def test_roles_and_independent_object_creation(self):
        for language in panel.LANGUAGES:
            for name, (early, late) in snapshots().items():
                rows = self.groups[language, name]
                self.assertEqual(set(rows), {"create", "initialize", "capture"})
                outer, definition = rows["create"]
                inside, init = rows["initialize"]
                separate, body = rows["capture"]
                self.assertEqual(outer["source"], inside["source"])
                self.assertNotEqual(outer["source"], separate["source"])
                self.assertLess(outer["span"][0], inside["span"][0])
                self.assertLessEqual(inside["span"][1], outer["span"][1])
                self.assertEqual(body["table"], late)
                self.assertEqual(init["table"], early if language == "python" else late)
                success = early.replace("F", "T") if language == "python" else "TTTT"
                self.assertEqual(definition["table"], success)

    def test_formal_initialization_and_caller_choices(self):
        for language in panel.LANGUAGES:
            py = language == "python"

            def table(name):
                row, = self.groups[language, name].values()
                return row[1]["table"]

            self.assertEqual(table("self"), "T" if py else "!")
            self.assertEqual(table("later"), "F" if py else "!")
            self.assertEqual(table("body-scope"), "T" if py else "F")
            self.assertEqual(table("early-shadow"), "F")
            self.assertEqual(table("earlier"), "FFF" if py else "TFT")
            self.assertEqual(table("earlier-negated"), "FFF" if py else "TTF")
            self.assertEqual(table("argument-overrides"), "TFT")
            self.assertEqual(table("argument-negated"), "TTF")
            self.assertEqual(table("body-binding"), "TTF")
            self.assertEqual(table("exception-when-true"), "!F!")
            self.assertEqual(table("exception-when-false"), "!!T")
            self.assertEqual(table("either-argument"), "TTT")

    def test_no_call_or_earlier_exposure(self):
        forbidden = {"call", "call_expression", "new_expression", "import", "import_statement",
                     "import_from_statement", "await", "yield", "yield_expression"}
        for item in self.inputs:
            data = item["source"].encode()
            root = panel.prior._parser(item["language"]).parse(data).root_node
            stack = [root]
            while stack:
                node = stack.pop()
                self.assertNotIn(node.type, forbidden)
                stack.extend(node.named_children)
            self.assertEqual(data.count(b"render"), 2)
            self.assertEqual(data.count(b"return render"), 1)
            self.assertLess(item["span"][1], data.index(b"return render"))

    def test_tables_do_not_turn_empty_domains_into_constants(self):
        for item, row in zip(self.inputs, self.labels, strict=True):
            self.assertEqual(item["id"], row["id"])
            directions = {c for c in row["table"] if c != "!"}
            if not directions:
                self.assertEqual((row["group"], row["verdict"]), ("abrupt", "unknown"))
            elif len(directions) > 1:
                self.assertEqual((row["group"], row["verdict"]), ("mixed", "unknown"))
            else:
                self.assertEqual(row["group"], "normal" if "!" in row["table"] else "closed")
                self.assertEqual(row["verdict"], "always-true" if directions == {"T"} else "always-false")
        for broken in ("", "TX", "! "):
            with self.assertRaises(ValueError):
                panel.label(broken)

    def test_nonmatching_target_refused(self):
        with self.assertRaises(ValueError):
            panel._position("python", "def render(a=True):\n    return @a@", "selected")
        with self.assertRaises(ValueError):
            panel._position("javascript", "const render = () => @false@;", "create")
