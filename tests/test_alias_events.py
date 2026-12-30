"""Declaration, path and budget controls for opt-in ticket observations."""
from dataclasses import replace
import json
import unittest

from jstring import Inspector
from jstring.alias_events import AliasContract, describe
from jstring.structure import enclosing
from evaluation.quality import alias_events as panel


def _typed(q):
    view = Inspector({q["file"]: q["source"]})
    file, c = q["file"], q["contract"]

    def anchor(pos):
        return view.evaluator.exact_node(file, pos["start"], pos["end"])

    node = anchor(q)
    unit = view._unit(enclosing(node), view.evaluator.language_of(file))
    request = AliasContract(file, node, tuple(map(anchor, c["tickets"])), tuple(map(anchor, c["events"])),
                            tuple(tuple(e["next"]) for e in c["events"]), c["initial"], tuple(c["allowed"]),
                            c["phase"])
    return (view._ensure_flow(), file, node, unit), request


def _manual(ext, source, literals, markers, *, reverse=False, prefix=""):
    source = prefix + source
    raw = source.encode()

    def position(text):
        start = raw.index(text.encode())
        return dict(start=start, end=start+len(text.encode()))

    events = [dict(**position(text), next=list(row)) for text, row in markers]
    contract = dict(tickets=list(map(position, literals)), events=events, phase="exit",
                    initial=0, allowed=[0])
    if reverse:
        contract["tickets"].reverse()
        contract["events"].reverse()
    return _typed(dict(file="Shape." + ext, source=source, start=len(prefix.encode()),
                       end=len(raw), contract=contract))


class AliasEventTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        questions, labels = panel.freeze()
        cls.cases = {q["key"]: (q, y) for q, y in zip(questions, labels, strict=True)}
        cls.hashes = panel.digest(questions), panel.digest(labels)

    def case(self, key):
        q, y = self.cases[key]
        args, contract = _typed(q)
        result = describe(*args, contract=contract)
        expected = "protected" if y["status"] == "unknown" else "exact"
        self.assertEqual(panel.grade(q, y, result), expected, (key, result))
        return result

    def unknown(self, args, spec):
        result = describe(*args, contract=spec)
        self.assertFalse(result["complete"])
        self.assertEqual(result["status"], "unknown")
        self.assertTrue(result["reasons"])
        for name in ("events", "slots", "pairs", "tickets", "parameters", "witnesses", "before",
                     "after", "states", "target", "assumptions"):
            self.assertFalse(result[name])

    def test_frozen_protocol_and_positions(self):
        self.assertEqual(self.hashes, ("b18b3a1a7e64b638ecfaf81e2373cdbdeaa1a288786bbe25c03858a664f37951",
                                       "b2f49b4247bddb9ab7bf01e33e0ec7050ae8511bdda2c77a9406026acc969b81"))
        for ext in panel._EXT:
            with self.subTest(extension=ext):
                after = self.case(ext + "/saved/after")
                self.assertEqual(after["pairs"][0]["relation"], "same")
                self.assertEqual(after["states"], [[0, 0]])
                self.assertEqual(after["witnesses"][0]["lastBefore"], [0, None])
                self.assertEqual(after["witnesses"][0]["lastAfter"], [0, 0])

    def test_correlations_and_joint_acceptance(self):
        self.assertEqual(self.case("java/repeated-guard/exit")["status"], "all")
        self.assertEqual(self.case("py/opposite/exit")["status"], "none")
        separate = self.case("go/independent/after")
        self.assertEqual(separate["status"], "mixed")
        self.assertEqual(separate["pairs"][0]["relation"], "mixed")
        joint = self.case("ts/joint/exit")
        self.assertEqual(joint["states"], [[0, 1], [1, 0]])
        self.assertEqual(joint["status"], "none")
        self.assertEqual(self.case("rs/three/after")["inputCount"], 4)

    def test_partial_presence_and_infinite_prefixes(self):
        partial = self.case("java/early/exit")
        self.assertEqual(partial["pairs"], [dict(left=0, right=1, relation="same", missing=True)])
        self.assertEqual(self.case("tsx/filtered/before")["status"], "unreachable")
        visits = self.case("c/cycle/after")
        self.assertEqual({w["repeated"] for w in visits["witnesses"]}, {False, True})
        self.assertEqual(visits["reachedInputs"], 2)
        self.assertEqual(self.case("js/cycle/exit")["reachedInputs"], 0)

    def test_exact_tree_and_contract_binding(self):
        q, _ = self.cases["java/same/after"]
        args, spec = _typed(q)
        _, other = _typed(q)
        for request in (None, other, replace(spec, file="Other.java"), replace(spec, tickets=other.tickets),
                        replace(spec, events=other.events), replace(spec, phase="exit"),
                        replace(spec, initial=True), replace(spec, tickets=()), replace(spec, allowed=(1, 1)),
                        replace(spec, tickets=(spec.tickets[0],) * 2)):
            self.unknown(args, request)

    def test_same_snapshot_different_contracts_do_not_cross(self):
        args, spec = _typed(self.cases["java/same/after"][0])
        answer = describe(*args, contract=spec)
        answer["events"].clear()
        answer["witnesses"][0]["bindingsAfter"].clear()
        self.assertEqual(describe(*args, contract=replace(spec, allowed=(1,)))["status"], "none")
        result = describe(*args, contract=spec)
        self.assertEqual(result["status"], "all")
        self.assertEqual(len(result["events"]), 2)
        self.assertEqual(result["witnesses"][0]["bindingsAfter"], [0, 1, 0])
        self.assertNotIn("pen", json.dumps(result))

    def test_lexical_scope_and_contract_order(self):
        source = "function draw(){ let x=139; open(x); { let x=286; close(x); } }"
        args, spec = _manual("js", source, ("139", "286"),
                             [("open(x)", (1, 2, 2)), ("close(x)", (2, 0, 2))], reverse=True)
        answer = describe(*args, contract=spec)
        self.assertTrue(answer["complete"], answer)
        self.assertEqual(answer["states"], [[2, 1]])
        self.assertEqual(answer["pairs"][0]["relation"], "distinct")
        self.assertEqual(answer["witnesses"][0]["lastBefore"], [0, 1])

    def test_uninitialized_or_unsupported_programs(self):
        for ext, source, numbers in (
            ("py", "def draw(flag: bool):\n    if flag:\n        x = 139\n    see(x)", ("139",)),
            ("ts", "function draw(){ let x=139; { see(x); let x=286; } }", ("139", "286")),
            ("cpp", "void draw(){ static int x=139; see(x); }", ("139",)),
            ("c", "void draw(void){ int x=139; int *p=&x; see(x); }", ("139",)),
            ("js", "function draw(flag){ let x=139; if(flag) {see(x);} }", ("139",)),
            ("go", "func draw(flag bool){ x:=139; flag=false; see(x) }", ("139",)),
            ("rs", "fn draw(n:i32){let x=139; see(x);}", ("139",)),
        ):
            with self.subTest(source=source):
                args, spec = _manual(ext, source, numbers, [("see(x)", (1, 0))])
                self.unknown(args, spec)

    def test_excessive_work_and_marker_shape(self):
        for key in ("java/protect/witness-budget", "rs/protect/too-many-events",
                    "ets/protect/duplicate-marker", "py/protect/unmarked-operation",
                    "cpp/protect/external-argument", "go/protect/computed-argument"):
            result = self.case(key)
            self.assertEqual(result["witnesses"], [])
            if "budget" in key:
                self.assertIn("limit", result["reasons"][0])

    def test_alias_write_and_multiple_allowed_states(self):
        source = "function draw(){let a=139;let b=286;let x=a;see(x);x=b;}"
        args, spec = _manual("js", source, ("139", "286"), [("see(x)", (1, 2, 0))])
        flow, file, _, unit = args
        offset = source.index("x=b;")
        point = flow.ev.exact_node(file, offset, offset + 4)
        request = replace(spec, node=point, phase="after", initial=1, allowed=(1, 2))
        result = describe(flow, file, point, unit, contract=request)
        self.assertEqual(result["status"], "all")
        self.assertEqual(result["states"], [[2, 1]])
        witness = result["witnesses"][0]
        self.assertEqual(witness["bindingsBefore"], [0, 1, 0])
        self.assertEqual(witness["bindingsAfter"], [0, 1, 1])
        self.assertEqual(witness["lastAfter"], [0])
        self.assertEqual(result["slots"][2]["writes"][-1]["sourceSlot"], 1)
        self.assertEqual(result["events"][0]["slot"], 2)

    def test_primitive_spelling_can_be_shadowed_outside_the_function(self):
        for prefix, signature in (("type i32 = u8;\n", ""), ("type bool = u8;\n", "flag: bool")):
            source = "fn draw(" + signature + "){let x: i32=139; see(x);}"
            args, spec = _manual("rs", source, ("139",), [("see(x)", (1, 0))], prefix=prefix)
            self.unknown(args, spec)
        # Unicode-normalized function names can match an ASCII marker.
        args, spec = _manual("py", "def ｓee():\n    x=139\n    see(x)", ("139",), [("see(x)", (1, 0))])
        self.unknown(args, spec)
