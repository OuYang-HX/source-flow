"""First-read locations on inert scalar drawing text."""
import unittest

from evaluation.quality import local_uses as oracle
from jstring.inspection import Inspector
from jstring.local_uses import describe
from jstring.structure import enclosing


def _context(view, file, span):
    node = view.evaluator.exact_node(file, *span)
    unit = view._unit(enclosing(node), view.evaluator.language_of(file))
    return view._ensure_flow(), file, node, unit


def _span(source, occurrence=0):
    # Only the marked local uses the spelling 'ink' in these snippets.
    pos = -1
    for _ in range(occurrence + 1):
        pos = source.encode().index(b"ink", pos + 1)
    return pos, pos + 3


def _answer(file, source, occurrence=0):
    return describe(*_context(Inspector({file: source}), file, _span(source, occurrence)))


def _offsets(rows):
    return [r["byteOffset"]["start"] for r in rows]


class LocalUsesTest(unittest.TestCase):
    def assertUnknown(self, row):
        self.assertEqual(row["status"], "unknown")
        self.assertFalse(row["complete"])
        self.assertTrue(row["reasons"])
        self.assertEqual((row["firstUses"], row["stops"]), ([], []))
        self.assertIsNone(row["declaration"])
        self.assertIsNone(row["definition"])

    def test_previous_and_new_values_are_distinct(self):
        source = "// 线条\nint row() { int ink = 1; ink = ink; return 0; }"
        previous, latest = (_answer("art.c", source, i) for i in (0, 1))
        self.assertEqual((previous["status"], latest["status"]), ("must", "never"))
        self.assertEqual(_offsets(previous["firstUses"]), [_span(source, 2)[0]])
        self.assertEqual(previous["declaration"], latest["declaration"])
        self.assertNotEqual(previous["definition"]["id"], latest["definition"]["id"])
        self.assertEqual(latest["stops"][0]["kind"], "exit")
        self.assertUnknown(_answer("art.c", source, 2))

    def test_conditional_order_and_dynamic_assumptions(self):
        source = "def color():\n    ink = 3\n    return ink if ink > 0 else 0\n"
        row = _answer("art.py", source)
        self.assertTrue(row["complete"] and row["assumptions"])
        self.assertEqual(_offsets(row["firstUses"]), [_span(source, 2)[0]])
        self.assertEqual(row["firstUses"][0]["line"], 3)
        self.assertUnknown(_answer("art.py", "def color(flag):\n    if flag:\n        ink = 2\n    return ink\n"))

    def test_literal_short_circuit_and_short_path(self):
        base = "fn draw(gate:bool)->i32 { let ink:i32=1; if %s && ink>0 { return 1; } 0 }"
        for cond, expected in (("false", "never"), ("gate", "may"), ("true", "must")):
            with self.subTest(cond=cond):
                result = _answer("art.rs", base % cond)
                self.assertEqual(result["status"], expected)
                self.assertEqual(len(result["firstUses"]), int(cond != "false"))
                self.assertEqual(len(result["stops"]), int(cond != "true"))

    def test_unordered_operands_preserve_unknown(self):
        for file, source in (
            ("art.c", "int draw() { int ink=1; if (ink==ink) return 1; return 0; }"),
            ("art.cpp", "int draw() { int ink=1; if (ink==ink) return 1; return 0; }"),
            ("art.go", "package art\nfunc draw() int { ink:=1; if ink==ink {return 1}; return 0 }"),
        ):
            with self.subTest(file=file):
                self.assertUnknown(_answer(file, source))
        ordered = "class Art { boolean draw() { int ink=1; return ink==ink; } }"
        row = _answer("Art.java", ordered)
        self.assertEqual(_offsets(row["firstUses"]), [_span(ordered, 1)[0]])

    def test_shadowed_slot_and_exit(self):
        text = "int draw(bool flag) { int ink=1; if(flag){ int ink=2; return ink; } return ink; }"
        outer, inner = (_answer("art.cpp", text, i) for i in (0, 1))
        self.assertNotEqual(outer["declaration"]["slot"], inner["declaration"]["slot"])
        self.assertEqual((outer["status"], inner["status"]), ("may", "must"))
        self.assertEqual(_offsets(outer["firstUses"]), [_span(text, 3)[0]])
        self.assertEqual(_offsets(inner["firstUses"]), [_span(text, 2)[0]])
        self.assertUnknown(_answer("Art.java", "class Art {" + text.replace("bool", "boolean") + "}"))
        self.assertUnknown(_answer("Art.java", "class Art {int draw(int ink) {{ int ink=2;return ink; }}}", 1))

    def test_cycles_and_recurrent_overwrite(self):
        base = "package art\nfunc draw(gate bool) int { ink:=1; for gate { %s }; return ink }"
        loop = _answer("art.go", base % "")
        self.assertEqual(loop["status"], "may")
        self.assertEqual([s["kind"] for s in loop["stops"]], ["cycle"])
        changed = _answer("art.go", base % "ink=2", 1)
        cut, = changed["stops"]
        self.assertEqual(cut["kind"], "overwrite")
        self.assertEqual(cut["definition"], changed["definition"]["id"])
        self.assertEqual(cut["byteOffset"], changed["definition"]["byteOffset"])

    def test_operand_update_before_store(self):
        source = "function draw(){let ink=0;ink+=2;return 0;}"
        for file in ("art.js", "art.ts", "art.tsx", "art.ets"):
            with self.subTest(file=file):
                first, update = (_answer(file, source, i) for i in (0, 1))
                self.assertEqual(_offsets(first["firstUses"]), [_span(source, 1)[0]])
                self.assertEqual(update["status"], "never")
                self.assertEqual(update["definition"]["kind"], "update")
                self.assertTrue(update["assumptions"])

    def test_closed_world_and_unsupported_effects(self):
        for file, source in (
            ("art.cpp", "int draw() { int ink=1; int &t=ink; return t; }"),
            ("art.cpp", "int draw() { volatile int ink=1; return ink; }"),
            ("art.c", "int draw() { int ink=1; if(true)return ink; return 0; }"),
            ("art.c", "int draw() { int ink=1; ink=0; return tone(ink); }"),
            ("art.go", "package art\nfunc draw() int {ink:=1; _=&ink;return ink}"),
            ("art.rs", "fn draw()->i32 { let ink=1; ink=2; ink }"),
            ("art.rs", "fn draw()->i32 { let ink=1; let brush=&ink; ink }"),
            ("art.js", "function draw(){let ink=1;let draw=()=>ink;return 0;}"),
            ("art.js", "async function draw(){let ink=1;return ink;}"),
            ("art.py", "async def draw():\n    ink=1\n    return ink\n"),
            ("art.ts", "function draw(p:bigint){let ink=1;return ink;}"),
            ("art.py", "def draw():\n    ink=1\n    try:\n        return ink\n    finally:\n        pass\n"),
        ):
            with self.subTest(file=file, source=source):
                self.assertUnknown(_answer(file, source))

    def test_selection_and_snapshot_identity(self):
        file = "shape.py"
        text = "def draw():\n    ink=1\n    return ink\n"
        view = Inspector({file: text})
        first = _context(view, file, _span(text))
        answer = describe(*first)
        answer["definition"]["byteOffset"].clear()
        answer["firstUses"][0].clear()
        self.assertEqual(describe(*first), _answer(file, text))
        self.assertUnknown(describe(first[0], file, first[2], None))
        for source, expected in ((text, "must"), (text.replace("return ink", "return 0"), "never")):
            updated = view.updated({file: source})
            context = _context(updated, file, _span(source))
            self.assertEqual(describe(*context)["status"], expected)
            if source != text:
                self.assertUnknown(describe(context[0], file, first[2], first[3]))

    def test_cold_and_warm_budget_consistency(self):
        # A large first-read fanout for one slot must not exhaust the
        # budget of another query or conceal an oversize proof on a hit.
        file = "art.py"
        source = "def draw(gate):\n    ink=1\n    hue=2\n" + (
            "    if gate:\n        return ink\n" * 65) + "    return hue\n"
        spans = [_span(source), (source.index("hue"), source.index("hue") + 3)]
        answers = []
        for order in (spans, list(reversed(spans))):
            view = Inspector({file: source})
            answers.append({s: describe(*_context(view, file, s)) for s in order})
        self.assertEqual(*answers)
        self.assertUnknown(answers[0][spans[0]])
        self.assertEqual(answers[0][spans[1]]["status"], "may")

    def test_registered_all_dialects(self):
        data = oracle.register()
        self.assertEqual(data["inventory"]["cases"], 331)
        self.assertEqual(len(data["inventory"]["groups"]), 10)
        for query in data["queries"]:
            with self.subTest(case=query["id"]):
                file = query["file"]
                view = Inspector({file: query["source"]})
                result = oracle._read(view, query, "typed")
                label = data["labels"][query["id"]]
                self.assertEqual(result["status"], label["status"])
                if label["status"] == "unknown":
                    self.assertUnknown(result)
                else:
                    self.assertTrue(result["complete"] and result["assumptions"])
                    self.assertEqual(oracle._events(result), oracle._events(label))
