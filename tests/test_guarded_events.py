"""Inert event examples and finite graph checks. Never evaluate target code."""
from copy import deepcopy
from dataclasses import replace
from importlib.util import find_spec
import json
import unittest

from evaluation.quality import guarded_events as oracle
from jstring import Inspector
from jstring.event_protocol import ProtocolContract, describe as independent
from jstring.guarded_events import _routes, describe
from jstring.structure import enclosing


def _request(ext, code, trigger="note()", target="pose()", *, view=None, row=(1, 1), allowed=(1,)):
    file = "Sheet." + ext
    view = view or Inspector({file: code})
    data = code.encode()

    def at(tag):
        marker = tag.encode()
        start = data.index(marker)
        node = view.evaluator.exact_node(file, start, start + len(marker))
        if node is None:
            raise AssertionError("expected exact selection")
        return node

    event = at(trigger)
    function = enclosing(event)
    node = at(target) if target else function
    clause = ProtocolContract(file, node, (event,), (row,), 0, allowed, "before" if target else "exit")
    return (view._ensure_flow(), file, node, view._unit(function, view.evaluator.language_of(file))), clause


def _read(*args, **options):
    params, contract = _request(*args, **options)
    return describe(*params, contract=contract)


class TestGuardedEvents(unittest.TestCase):
    def unknown(self, report):
        self.assertIs(report["complete"], False)
        self.assertEqual((report["status"], report["phase"]), ("unknown", "unknown"))
        self.assertTrue(report["reasons"])
        for key in ("states", "before", "after", "witnesses", "parameters", "events", "assumptions"):
            self.assertEqual(report[key], [])
        for key in ("inputCount", "reachedInputs", "target"):
            self.assertIsNone(report[key])

    def test_frozen_grammar_inventory(self):
        report = oracle.measure()
        # The ArkTS package is an optional dependency on some platforms.
        for lang, grades in report["languages"].items():
            if lang == "arkts" and find_spec("tree_sitter_arkts") is None:
                continue
            self.assertEqual(grades, {"exact": {"javascript": 2, "python": 21}.get(lang, 20),
                                      "protected": 1 if lang == "javascript" else 4}, lang)
        if find_spec("tree_sitter_arkts") is not None:
            self.assertEqual(report["grades"], {"exact": 163, "protected": 33})
            self.assertEqual(report["historyGrades"], {"exact": 24, "protected": 8})
            self.assertEqual((report["equivalent"], report["unchanged"]), (24, 32))

    def test_scorer_checks_concrete_inputs_and_graph(self):
        q, label = next(pair for pair in oracle.inventory()["pairs"] if pair[0]["key"] == "python/same")
        view = Inspector({q["file"]: q["source"]})
        answer = oracle._query(view, q, False)
        graph = view.at(q["file"], **q["selected"], facts="control")["facts"]["control"]
        self.assertEqual(oracle.classify(q, label, answer, graph), "exact")
        for field, bad in (("inputs", [False]), ("blocks", []), ("supportCount", 5)):
            changed = deepcopy(answer)
            changed["witnesses"][0][field] = bad
            self.assertNotEqual(oracle.classify(q, label, changed, graph), "exact")

    def test_rust_bool_and_complement(self):
        code = "fn frame(flag: bool) { if flag {note();} if flag {pose();} }"
        for text, state in ((code, 1), (code.replace("flag {pose", "!flag {pose"), 0)):
            report = _read("rs", text)
            self.assertTrue(report["complete"], report["reasons"])
            self.assertEqual((report["inputCount"], report["reachedInputs"]), (2, 1))
            self.assertEqual(report["states"], [state])

    def test_rust_unproved_boolean_declarations_are_unknown(self):
        code = "fn frame(flag: bool) { note(); pose(); }"
        for text in ("type bool=u8;" + code, "use surface::bool;" + code, "use surface::*;" + code,
                     code.replace("bool", "i16"), code.replace("flag", "mut flag"),
                     code.replace("note()", "note(flag)")):
            result = _read("rs", text, trigger="note(flag)" if "note(flag)" in text else "note()")
            self.assertFalse(result["complete"], text)
            self.assertTrue(result["reasons"])

    def test_rust_public_exit_contract(self):
        file, text = "frame.rs", "fn frame(x: bool){ if x { note(); } pose(); }"
        start = text.index("note()")
        spec = dict(events=[dict(start=start, end=start+6, next=[1, 1])], allowed=[1], initial=0, phase="exit")
        view = Inspector({file: text})
        reply = view.assess(file, 0, len(text), fact="guarded_events", contract=spec)
        self.assertEqual(reply["facts"]["guarded_events"]["status"], "mixed")

    def test_realizable_order_and_disjoint_support(self):
        code = ("def draw(solid: bool, small: bool):\n"
                "    if solid and small: note()\n    if solid or small: pose()\n")
        args, contract = _request("py", code)
        answer = describe(*args, contract=contract)
        self.assertEqual(answer["states"], [0, 1])
        self.assertEqual(answer["inputCount"], 4)
        self.assertEqual(answer["reachedInputs"], 3)
        self.assertEqual({w["before"]: w["supportCount"] for w in answer["witnesses"]}, {0: 2, 1: 1})
        amended = code.replace("or small", "and small")
        args, contract = _request("py", amended)
        self.assertEqual(independent(*args, contract=contract)["status"], "mixed")
        self.assertEqual(describe(*args, contract=contract)["status"], "all")

    def test_literal_locals_and_an_ordinary_parameter_name(self):
        samples = {
            "java": ("class Art {void sheet(boolean bool){if(bool){int x=1;} if(bool){int y=2;}}}",
                     "int x=1;", "int y=2;"),
            "py": ("def slide(chosen: bool):\n    if chosen: x=1\n    if chosen: y=2\n", "x=1", "y=2"),
            "ts": ("function slide(b:boolean){if(b){const x=1;} if(b){const y=2;}}", "const x=1;", "const y=2;"),
            "c": ("void slide(_Bool b){if(b){int x=1;} if(b){int y=2;}}", "int x=1;", "int y=2;"),
            "cpp": ("void slide(bool b){if(b){int x=1;} if(b){int y=2;}}", "int x=1;", "int y=2;"),
        }
        for ext, case in samples.items():
            with self.subTest(ext=ext):
                result = _read(ext, *case)
                self.assertEqual(result["status"], "all")
                self.assertEqual(result["reachedInputs"], 1)

    def test_loop_visits_and_no_exit_vacuity(self):
        code = "def draw(flag: bool):\n    while flag:\n        note()\n        pose()\n"
        cycle = (1, 2, 3, 4, 5, 6, 7, 0)
        result = _read("py", code, row=cycle)
        self.assertEqual(result["states"], list(range(8)))
        self.assertEqual({(w["before"], w["repeated"]) for w in result["witnesses"]},
                         {(1, False)} | {(s, True) for s in range(8)})
        self.assertEqual(max(w["blocks"].count(result["target"]["block"]) for w in result["witnesses"]), 9)
        done = _read("py", code, target=None, row=cycle)
        self.assertEqual(done["states"], [0])
        self.assertEqual(done["witnesses"][0]["inputs"], [False])
        never = _read("py", code.replace("while flag", "while True"), target=None, row=cycle)
        self.assertEqual(never["status"], "unreachable")
        self.assertEqual(never["reachedInputs"], 0)
        self.assertEqual(never["witnesses"], [])
        do = _read("java", "class Ink{void draw(boolean pressed){do{if(pressed)note(); pose();}while(pressed);}}")
        self.assertEqual(do["reachedInputs"], 2)
        self.assertEqual([w["inputs"] for w in do["witnesses"] if w["repeated"]], [[True]])

    def test_masked_types_effects_and_partial_guards(self):
        for ext, code in (
            ("c", "int true=0; void s(_Bool f){ if(true)note(); pose(); }"),
            ("c", "int false=1; void s(_Bool f){ if(false)note(); pose(); }"),
            ("c", "void s(volatile _Bool f){if(f)note(); if(f)pose();}"),
            ("cpp", "void s(bool &f){if(f)note(); if(f)pose();}"),
            ("cpp", "void s(bool f){if(f)note(); {bool f=false; if(f)pose();}}"),
            ("cpp", "void s(bool f){if(bool x=f; x)note(); if(f)pose();}"),
            ("java", "class S{boolean f; void s(){if(f)note(); if(f)pose();}}"),
            ("ts", "function s(f:boolean){if(f)note(); arguments[0]=false; if(f)pose();}"),
            ("ts", "function s(f?:boolean){if(f)note(); if(f)pose();}"),
            ("ts", "function s(f:boolean){if(f)note(); if(f||decide())pose();}"),
            ("js", "function s(f){if(f)note(); if(f)pose();}"),
            ("py", "bool=int\ndef s(f:bool):\n    if f: note()\n    if f: pose()\n"),
            ("py", "def s(f:bool):\n    if f: note()\n    if False: f=False\n    if f: pose()\n"),
            ("py", "def s(f:bool):\n    def inner(): return f\n    if f: note()\n    pose()\n"),
        ):
            with self.subTest(ext=ext, code=code):
                self.unknown(_read(ext, code))

    def test_stale_contract_duplicate_event_and_unbound_phase(self):
        source = "def draw(flag: bool):\n    if flag: note()\n    if flag: pose()\n"
        args, valid = _request("py", source)
        foreign = _request("py", source)[1]
        for req in (None, foreign, replace(valid, events=foreign.events), replace(valid, phase="exit"),
                    replace(valid, events=valid.events * 2, transitions=valid.transitions * 2),
                    replace(valid, allowed=(True,)), replace(valid, initial=-1)):
            self.unknown(describe(*args, contract=req))

    def test_snapshot_cache_and_go_package_edit(self):
        src = "package page\nfunc draw(large bool){ if large {note()}; if large {pose()} }\n"
        files = {"Sheet.go": src}
        view = Inspector(files)
        args, contract = _request("go", src, view=view)
        earlier = describe(*args, contract=contract)
        saved = deepcopy(earlier)
        self.assertEqual(saved["status"], "all")
        earlier["states"].clear()
        earlier["parameters"][0].clear()
        earlier["witnesses"][0]["blocks"].clear()
        self.assertEqual(describe(*args, contract=replace(contract, allowed=()))["status"], "none")
        self.assertEqual(len(args[0]._guarded_event_cache.results), 1)
        changed = {**files, "Paint.go": "package page\ntype bool uint\n"}
        for other in (view.updated(changed), Inspector(changed)):
            self.unknown(_read("go", src, view=other))
        self.assertEqual(describe(*args, contract=contract), saved)
        for needle in ("large", "pose", "draw", "note"):
            self.assertNotIn(needle, json.dumps(saved))

    def test_path_and_witness_budgets_return_no_partial_claim(self):
        cycle = (1, 2, 3, 4, 5, 6, 7, 0)
        loop = "    while True:\n        note()\n        pose()\n"
        source = "def draw():\n" + loop + "        pass\n" * 230
        answer = _read("py", source, row=cycle)
        self.unknown(answer)
        self.assertIn("witness", answer["reasons"][0])
        prefix = "def draw(" + ", ".join(t + ": bool" for t in "abcdef") + "):\n"
        split = "".join(f"    if {t}: pass\n" for t in "abcdef")
        answer = _read("py", prefix + split + loop + "        pass\n" * 50, row=cycle)
        self.unknown(answer)
        self.assertIn("exploration", answer["reasons"][0])

    def test_symbolic_inputs_match_finite_concrete_walks(self):
        # Two independent truth tables. Edges join at a cycle that can
        # revisit the target in a different state for the same assignment.
        for mask in range(16):
            for back in range(16):
                edges = [[(2, 15)], [], [(3, mask), (4, 15 ^ mask)], [(4, 15)],
                         [(2, back), (1, 15 ^ back)]]
                table = {3: (1, 2, 0), 4: (2, 1, 0)}
                expected = {}
                for i in range(4):
                    step, seen = (0, 0, False), set()
                    while step not in seen:
                        seen.add(step)
                        b, state, prior = step
                        if b == 1:
                            break
                        after = table[b][state] if b in table else state
                        if b == 4:
                            expected.setdefault((state, after, prior), set()).add(i)
                        target = next(dst for dst, bits in edges[b] if bits & (1 << i))
                        step = target, after, prior or b == 4
                proof, count = _routes(edges, 2, 4, table, 0)
                self.assertEqual(count, 4)
                self.assertEqual(len(proof), len(expected))
                for witness in proof:
                    group = expected[witness["before"], witness["after"], witness["repeated"]]
                    self.assertEqual(witness["supportCount"], len(group))
                    first, second = witness["inputs"]
                    self.assertIn(2 * first + second, group)
