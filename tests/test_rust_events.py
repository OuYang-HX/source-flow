"""Rust source stays inert. Exercise both public event contracts and their evidence."""
from __future__ import annotations

from copy import deepcopy
import unittest

from evaluation.quality import rust_events as oracle
from jstring import Inspector, event_order, event_protocol
from jstring.structure import enclosing


FILE = "Stage.rs"
HEADER = "// 画布\npub fn stage(again: bool, pause: bool, end: usize) -> () "


def _span(source, text):
    start = source.encode().index(text.encode())
    return dict(start=start, end=start + len(text.encode()))


def _request(source, target, fact, request, *, view=None):
    view = view or Inspector({FILE: source})
    answer = view.assess(FILE, **_span(source, target), fact=fact, contract=request)
    return answer["facts"][fact]


def _order(source, prior, target, **kw):
    return _request(source, target, oracle.ORDER, dict(predecessor=_span(source, prior)), **kw)


def _protocol(source, events, target, *, phase="before", view=None):
    rows = [dict(_span(source, text), next=row) for text, row in events]
    contract = dict(events=rows, initial=0, allowed=[1], phase=phase)
    return _request(source, target, oracle.PROTOCOL, contract, view=view)


class RustEventTests(unittest.TestCase):
    def unknown(self, result):
        self.assertIs(result["complete"], False, result)
        self.assertEqual(result["status"], "unknown")
        self.assertTrue(result["reasons"])
        self.assertIsNone(result["target"])
        self.assertFalse(result.get("predecessor"))
        for key in ("assumptions", "witnesses", "events", "states"):
            self.assertFalse(result.get(key))

    def test_frozen_words_and_witnesses(self):
        inputs, labels = oracle.freeze()
        result = oracle.run()
        self.assertEqual(result["inventory"]["sources"], 64)
        self.assertEqual(result["inventory"]["sites"], 188)
        self.assertEqual(result["totals"], {
            oracle.ORDER: {"conditional": 28, "protected": 38},
            oracle.PROTOCOL: {"conditional": 84, "protected": 38},
        })
        for query, label, row in zip(inputs, labels, result["rows"], strict=True):
            self.assertEqual(query["key"], label["key"])
            self.assertEqual(row["key"], query["key"])
            if row["grade"] == "conditional":
                forged = deepcopy(row)
                forged["answer"]["target"]["byteOffset"]["start"] += 1
                self.assertEqual(oracle.grade(query, label, forged), "invalid-evidence")
                if row["answer"]["witnesses"]:
                    forged = deepcopy(row)
                    forged["answer"]["witnesses"].pop()
                    self.assertEqual(oracle.grade(query, label, forged), "invalid-evidence")

    def test_transfer_and_call_aliases_share_blocks_but_keep_requested_positions(self):
        source = HEADER + "{ while again { paint();; if pause { break /* done */; } continue; } frame() }\n"
        for name, statement, expected in (("paint()", "paint();", "mixed"), ("break", "break /* done */;", "none"),
                                          ("continue", "continue;", "mixed")):
            with self.subTest(name=name):
                same = _order(source, statement, name)
                self.assertTrue(same["complete"])
                self.assertEqual(same["status"], expected)
                self.assertEqual(same["firstVisit"], "none")
                self.assertEqual(same["repeatVisit"], "all" if expected == "mixed" else "unreachable")
                self.assertEqual(same["target"]["block"], same["predecessor"]["block"])
                self.assertEqual(same["target"]["byteOffset"], _span(source, name))
                self.assertEqual(same["predecessor"]["byteOffset"], _span(source, statement))
                self.unknown(_protocol(source, [(name, [1, 0]), (statement, [0, 1])], "frame()"))
        self.assertEqual(_order(source, "break", "frame()")["status"], "mixed")
        for bad in ("paint();;", "paint", "break /* done */", "again", "if pause { break /* done */; }"):
            self.unknown(_order(source, bad, "frame()"))

    def test_transfer_state_and_unreachable_tail(self):
        source = HEADER + "{ loop { paint(); if pause { return; } break; skipped(); } finish() }\n"
        self.assertEqual(_order(source, "break", "finish()")["status"], "all")
        self.assertEqual(_order(source, "return;", "finish()")["status"], "none")
        self.assertEqual(_order(source, "paint()", "skipped();")["status"], "unreachable")
        target = source[source.index("pub fn"):].strip()
        events = [("paint()", [1, 1, 1]), ("return", [2, 2, 2]), ("break;", [0, 0, 0])]
        after = _protocol(source, events, "return;", phase="after")
        self.assertEqual((after["before"], after["after"], after["status"]), ([1], [2], "none"))
        done = _protocol(source, events, target, phase="exit")
        self.assertEqual(done["states"], [0, 2])
        self.assertEqual(done["target"]["line"], 2)
        end = len(source.rstrip().encode())
        self.assertEqual(done["target"]["byteOffset"], dict(start=end, end=end))
        self.unknown(_protocol(source, events, "finish()", phase="exit"))

    def test_declarations_and_loop_binding_do_not_lift_subexpressions(self):
        source = HEADER + "{ let mut tint: usize = 0; for col in 1..end { tint = col; } shade(tint) }\n"
        self.assertEqual(_order(source, "let mut tint: usize = 0;", "shade(tint)")["status"], "all")
        self.assertEqual(_order(source, "tint = col;", "shade(tint)")["status"], "mixed")
        for prior in ("tint = col", "col", "1..end", "tint", "usize"):
            self.unknown(_order(source, prior, "shade(tint)"))

    def test_boundaries_apply_to_the_whole_function(self):
        for prefix, middle in (
                ("#[cfg(test)]\n/* palette */\n", ""), ("#![cfg(test)]\n", ""), ("", "let shade = || tint();"),
                ("", "if !pause { brush!(); }"), ("", "let c = choose()?;"), ("", "if decide() { stop(); }"),
                ("", "while let Some(frame) = next() { draw(frame); }"), ("", "if pause { return stop(); }"),
                ("", "let shade = loop { break 3; };"), ("", "if again { let cell = { stop(); 1 }; }"),
                ("", "for col in 0..=end { tick(); }"), ("", "if again { loop { break 'outer; } }"),
                ("", "let x = 5; x"), ("", "draw(choose())"), ("", "if again { draw(); } else { sheet.draw() }"),
                ("// stage\n" * 513, ""), ("", "if again {" * 40 + "draw();" + "}" * 40)):
            with self.subTest(prefix=prefix[:30], middle=middle[:50]):
                source = prefix + HEADER + "{ paint(); finish(); " + middle + " }\n"
                self.unknown(_order(source, "paint()", "finish()"))
                self.unknown(_protocol(source, [("paint()", [0, 1])], "finish()"))

    def test_identity_is_stronger_than_equal_offsets(self):
        source = HEADER + "{ paint(); finish(); }\n"
        a, b = (Inspector({FILE: source}) for _ in range(2))

        def locate(view, text):
            offsets = _span(source, text)
            return view.evaluator.exact_node(FILE, offsets["start"], offsets["end"])

        first, last, stale = locate(a, "paint()"), locate(a, "finish()"), locate(b, "finish()")
        unit = a._unit(enclosing(last), "rust")
        args = a._ensure_flow(), FILE, last, unit
        self.assertNotEqual(last, stale)
        for req in (event_order.OrderContract(FILE, last, stale), event_order.OrderContract(FILE, stale, first),
                    event_order.OrderContract("Other.rs", last, first)):
            self.unknown(event_order.describe(*args, contract=req))
        steps = event_protocol.ProtocolContract(FILE, last, (first, stale), ((1, 1), (0, 0)), 0, (1,), "before")
        self.unknown(event_protocol.describe(*args, contract=steps))

    def test_modified_snapshot_and_returned_rows_are_independent(self):
        source = HEADER + "{ paint(); shade(); finish() }\n"
        updated = source.replace("shade()", "return ")
        a = Inspector({FILE: source})
        b = a.updated({FILE: updated})
        events = [("paint()", [1, 1])]
        result = _protocol(source, events, "finish()", view=a)
        self.assertEqual(result["status"], "all")
        result["witnesses"][0]["blocks"].clear()
        result["events"][0]["byteOffset"].clear()
        self.assertEqual(_protocol(updated, events, "finish()", view=b)["status"], "unreachable")
        self.assertEqual(_protocol(source, events, "finish()", view=a), _protocol(source, events, "finish()"))

    def test_malformed_source_and_contract(self):
        source = HEADER + "{ ink(); done(); }\n"
        malformed = source.replace("done();", "done(); if {")
        result = _order(malformed, "ink()", "done()")
        self.assertFalse(result["complete"])
        self.assertTrue(result["reasons"])
        self.assertFalse(result.get("witnesses"))
        with self.assertRaises(ValueError):
            _request(source, "done()", oracle.ORDER, dict(predecessor=dict(start=0, end=0)))
