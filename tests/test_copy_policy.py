"""Declaration requirements on synthetic, source-only C++ drawing classes."""
from hashlib import sha256
import json
import unittest

from evaluation.quality import copy_policy as trial
from jstring import Inspector
from jstring.copy_policy import CopyPolicy, CopyRequirement, describe
from jstring.structure import enclosing


FILE = "Board.cpp"
ORDINARY = (("implicit", "defaulted"), ("defaulted", "defaulted"))
DISABLED = (("implicit", "deleted"), ("defaulted", "deleted"), ("deleted", "deleted"))
CUSTOM = (("handwritten", "handwritten"),)
EXPLICIT_DELETE = (("deleted", "deleted"),)


def setup(source, anchor="Palette"):
    inspector = Inspector({FILE: source})
    ev = inspector.evaluator
    data = source.encode()

    def find(word):
        start = data.index(word.encode())
        return ev.exact_node(FILE, start, start + len(word.encode()))

    node = find(anchor)
    unit = inspector._unit(enclosing(node), "cpp")
    return (inspector._ensure_flow(), FILE, node, unit), find


def ask(args, member, ctor=ORDINARY, assign=ORDINARY):
    contract = CopyPolicy(FILE, args[2], (CopyRequirement(member, ctor, assign),))
    return describe(*args, contract=contract)


class CopyPolicyTests(unittest.TestCase):
    def test_uncontracted_retains_unmodified_facts_without_strategy(self):
        source = "struct Palette { int *tone = nullptr; Palette(Palette&&) = default; };"
        args, _ = setup(source)
        answer = describe(*args)
        self.assertFalse(answer["complete"])
        self.assertEqual(answer["verdict"], "unknown")
        self.assertTrue(answer["reasons"])
        self.assertFalse(answer["checks"])
        expected = Inspector({FILE: source}).at(FILE, *args[2].byte_range, facts="copy_members")
        self.assertEqual(answer["declarations"], expected["facts"]["copy_members"])
        self.assertTrue(answer["bothCopiesDeleted"])
        self.assertEqual(answer["explicitMoves"][0]["form"], "defaulted")

    def test_same_source_opposite_contracts_no_source_text(self):
        source = "// 画板\nstruct Palette { const int *accent = nullptr; };"
        args, node = setup(source)
        member = node("accent")
        default = ask(args, member)
        self.assertEqual(default["verdict"], "meets")
        self.assertEqual(default["checks"][0]["member"]["line"], 2)
        first = ask(args, member, CUSTOM, ORDINARY)
        self.assertTrue(first["complete"])
        self.assertEqual(first["verdict"], "deviates")
        self.assertFalse(first["checks"][0]["copyConstructor"])
        self.assertTrue(first["checks"][0]["copyAssignment"])
        self.assertEqual(default["declarations"], first["declarations"])
        for word in ("Palette", "accent", "nullptr", "画板"):
            self.assertNotIn(word, json.dumps(first, ensure_ascii=False))

    def test_defaulted_and_deleted_spellings_are_independent(self):
        source = ("class Palette { int *const tone = nullptr; "
                  "Palette& operator=(const Palette&) = default; };")
        args, node = setup(source)
        self.assertEqual(ask(args, node("tone"), ORDINARY, DISABLED)["verdict"], "meets")
        status = ask(args, node("tone"), ORDINARY, EXPLICIT_DELETE)
        self.assertEqual(status["verdict"], "deviates")
        op = status["declarations"]["copyAssignment"]
        self.assertEqual((op["form"], op["status"]), ("defaulted", "deleted"))
        self.assertEqual(op["causes"][0]["kind"], "const-member")

    def test_deleted_move_is_not_proof_of_mobility(self):
        source = ("struct Palette { int *ink; Palette(Palette&&) = delete; "
                  "Palette& operator=(Palette&&) = delete; };")
        args, node = setup(source)
        result = ask(args, node("ink"), DISABLED, DISABLED)
        self.assertEqual(result["verdict"], "meets")
        self.assertTrue(result["bothCopiesDeleted"])
        self.assertEqual([m["form"] for m in result["explicitMoves"]], ["deleted", "deleted"])
        self.assertNotIn("moveOnly", result)
        self.assertEqual(ask(args, node("ink"), EXPLICIT_DELETE, DISABLED)["verdict"], "deviates")

    def test_move_evidence_survives_explicit_copies_in_source_order(self):
        record = ("struct Palette { int *ink; Palette(const Palette&) = delete; "
                  "Palette& operator=(const Palette&) = delete; "
                  "Palette& operator=(Palette&& other) {return *this;} Palette(Palette&&); }")
        args, node = setup(record + ";", record)
        row = ask(args, node("ink"), EXPLICIT_DELETE, EXPLICIT_DELETE)
        self.assertEqual(row["verdict"], "meets")
        self.assertEqual([s["kind"] for s in row["explicitMoves"]], ["move-assignment", "move-constructor"])
        self.assertEqual([s["form"] for s in row["explicitMoves"]], ["handwritten", "declared"])
        for move in row["explicitMoves"]:
            site = move["site"]
            self.assertEqual(site["file"], FILE)
            span = site["byteOffset"]
            self.assertIn("Palette&&", record[span["start"]:span["end"]])
        self.assertFalse(row["declarations"]["copyConstructor"]["causes"])

    def test_unimplemented_copy_and_unsupported_records(self):
        args, find = setup("struct Palette { int *layer; Palette(const Palette&); };")
        result = ask(args, find("layer"), CUSTOM, ORDINARY)
        self.assertFalse(result["complete"])
        self.assertFalse(result["checks"])
        self.assertIsNone(result["bothCopiesDeleted"])
        self.assertEqual(result["declarations"]["copyConstructor"]["form"], "declared")
        self.assertEqual(result["explicitMoves"], [])
        for src in ("struct Band {}; struct Palette : Band { int *layer; };",
                    "template<class T> struct Palette { int *layer; };",
                    "using Tint = int; struct Palette { Tint *layer; };"):
            args, find = setup(src)
            item = ask(args, find("layer"))
            self.assertEqual(item["verdict"], "unknown")
            self.assertIsNone(item["explicitMoves"])
            self.assertFalse(item["checks"])

    def test_ordinary_copy_signatures_and_unrelated_members(self):
        source = ("struct Palette { int *tone; Palette(const Palette&, int shade = 0) {} "
                  "Palette& operator=(Palette other) { return *this; } "
                  "Palette(double value); int *sample(); };")
        args, find = setup(source)
        item = ask(args, find("tone"), CUSTOM, CUSTOM)
        self.assertEqual(item["verdict"], "meets")
        self.assertEqual(len(item["declarations"]["pointers"]), 1)
        self.assertEqual(item["explicitMoves"], [])

    def test_scope_anchor_and_partial_field_selection(self):
        source = "struct Tile {int *side;}; struct Palette {int *aqua, *rose; static int *sample; int row;};"
        args, find = setup(source)
        _, foreign = setup(source)
        aqua = CopyRequirement(find("aqua"), ORDINARY, ORDINARY)
        rose = CopyRequirement(find("rose"), ORDINARY, ORDINARY)
        policy = CopyPolicy(FILE, args[2], (rose, aqua))
        report = describe(*args, contract=policy)
        self.assertEqual(report["verdict"], "meets")
        self.assertEqual(report["checks"][0]["member"]["byteOffset"]["start"], find("aqua").start_byte)
        self.assertEqual(len(ask(args, find("rose"))["checks"]), 1)
        for member in (find("side"), find("sample"), find("row"), foreign("rose")):
            self.assertEqual(ask(args, member)["verdict"], "unknown")
        for policy in (CopyPolicy("Other.cpp", args[2], (aqua,)), CopyPolicy(FILE, foreign("Palette"), (aqua,)),
                       CopyPolicy(FILE, args[2], (aqua, aqua)), CopyPolicy(FILE, args[2], ()),
                       CopyPolicy(FILE, args[2], (aqua, CopyRequirement(find("rose"), CUSTOM, ORDINARY)))):
            item = describe(*args, contract=policy)
            self.assertFalse(item["complete"])
            self.assertEqual(item["verdict"], "unknown")
            self.assertFalse(item["checks"])

    def test_invalid_options_and_budget_never_publish_partial_checks(self):
        fields = [f"color{i:02d}" for i in range(33)]
        args, find = setup("struct Palette {int *" + ", *".join(fields) + ";};")
        rules = tuple(CopyRequirement(find(x), ORDINARY, ORDINARY) for x in fields)
        self.assertEqual(describe(*args, contract=CopyPolicy(FILE, args[2], rules[:32]))["verdict"], "meets")
        exceeded = describe(*args, contract=CopyPolicy(FILE, args[2], rules))
        self.assertFalse(exceeded["checks"])
        self.assertEqual(exceeded["verdict"], "unknown")
        for options in (None, (), (("implicit", "handwritten"),), (("declared", "unknown"),),
                        ("defaulted",), (("x",),), ([1],), ORDINARY * 2):
            report = ask(args, find(fields[-1]), options)
            self.assertFalse(report["complete"])
            self.assertTrue(report["reasons"])
            self.assertFalse(report["checks"])

    def test_independent_registration_and_no_cross_query_state(self):
        panel = trial.panel()
        self.assertEqual(sha256(trial.encode(panel)).hexdigest(),
                         "fa17950600556ccacaa2ef3b626d1fa27be4ceb9040e92b91ae2d635741a9f54")
        self.assertEqual(len(panel), 162)
        source = "struct Palette { int *tone; Palette(Palette&&) = default; };"
        args, find = setup(source)
        answer = ask(args, find("tone"), DISABLED, DISABLED)
        answer["checks"][0]["member"].clear()
        answer["declarations"]["copyConstructor"]["causes"].clear()
        again = ask(args, find("tone"), DISABLED, DISABLED)
        self.assertEqual(again["checks"][0]["member"]["file"], FILE)
        self.assertEqual(len(again["declarations"]["copyConstructor"]["causes"]), 1)
