"""Paint strokes on independent flags, using syntax trees only."""
import unittest

from jstring import Inspector
from jstring.dataflow import DataFlow
from jstring.model import children
from jstring.portable_totals import analyze
from jstring.typed_calls import TypedCalls


_HEADS = {
    "js": "function draw(a,b)",
    "ts": "function draw(a:boolean,b:boolean):void",
    "tsx": "function draw(a:boolean,b:boolean)",
    "ets": "function draw(a:boolean,b:boolean):void",
    "c": "void draw(_Bool a, _Bool b)",
    "cpp": "void draw(bool a, bool b)",
    "go": "package art\nfunc draw(a,b bool)",
    "rs": "fn draw(a:bool,b:bool)",
}


def _select(ext, body, header=None):
    file = "paint." + ext
    source = (header or _HEADS[ext]) + " {\n" + body + "\n}\n"
    view = Inspector({file: source})
    ev = view.evaluator
    root = ev.root_of(file)
    assert root, ev.source_error(file)
    node = children(root)[-1]
    unit = view._unit(node, ev.language_of(file))
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    stack, sites = [node], []
    while stack:
        item = stack.pop()
        if item.type == "call_expression" and item.text.startswith(b"dot("):
            sites.append(item)
        stack.extend(reversed(children(item)))
    return flow, file, node, unit, tuple(sites)


class PortableTotalsTests(unittest.TestCase):
    def test_correlated_across_branches(self):
        for ext in _HEADS:
            with self.subTest(ext=ext):
                args = _select(ext, "if (a) { dot(); } else { line(); }\n"
                               "if (!a) { dot(); }\nif (b) { return; }\ndot();")
                low, high, evidence, assumptions = analyze(*args)
                self.assertEqual((low, high), (1, 2))
                self.assertTrue(assumptions)
                self.assertEqual([e["role"] for e in evidence].count("callback"), 1)
                selected = []
                for item in evidence:
                    offset = item["byteOffset"]
                    node = args[0].ev.exact_node(item["file"], offset["start"], offset["end"])
                    self.assertEqual(node.start_point.row + 1, item["line"])
                    if item["role"] == "call":
                        selected.append(node)
                self.assertEqual(tuple(selected), args[-1])

    def test_complements_and_dead_sites(self):
        for ext in _HEADS:
            with self.subTest(ext=ext):
                args = _select(ext, "if (a && b) { dot(); }\nif (!a || !b) { dot(); }\nreturn;\ndot();")
                self.assertEqual(analyze(*args)[:2], (1, 1))
                self.assertEqual(analyze(*args[:-1], args[-1][-1:])[:2], (0, 0))

    def test_reject_unsupported_tail_and_bindings(self):
        for ext, body in [
            ("js", "dot(); return; while(a) { line(); }"),
            ("ts", "dot(); if (paint()) dot();"),
            ("tsx", "dot(); if (a) { let a = false; }"),
            ("ets", "dot(); a = b;"),
            ("c", "dot(); if (a) { dot(line()); }"),
            ("cpp", "dot(); if (bool a = b) dot();"),
            ("go", "dot(); if a := b; a { dot() }"),
            ("rs", "dot(); line!();"),
            ("js", "dot(); function line() { dot(); }"),
            ("js", "dot(); if (a) a();"),
            ("js", "dot(); eval();"),
            ("js", "dot(); line();" + "line();" * 180),
            ("js", "dot();" * 17),
            ("js", "dot();" + " " * 65536),
            ("js", "dot();" + "{" * 17 + "line();" + "}" * 17),
        ]:
            with self.subTest(ext=ext, length=len(body)):
                with self.assertRaises(ValueError):
                    analyze(*_select(ext, body))

    def test_outer_scope(self):
        for ext, header in [
            ("rs", "#[paint]\nfn draw()"),
            ("js", "let dot = line; dot = tint; function draw()"),
            ("js", "function tint(){ dot = line; } function draw()"),
            ("c", "#define dot line\nvoid draw(void)"),
            ("cpp", "void dot(); void dot(int); void draw()"),
        ]:
            with self.subTest(ext=ext), self.assertRaises(ValueError):
                analyze(*_select(ext, "dot();", header))
        for ext, header in [
            ("ts", "function draw(dot:()=>void)"),
            ("js", "function draw(dot)"),
            ("c", "void dot(void); void draw(void)"),
            ("rs", "fn dot() {} fn draw()"),
        ]:
            with self.subTest(ext=ext):
                self.assertEqual(analyze(*_select(ext, "dot();", header))[:2], (1, 1))

    def test_boundary_and_selection_by_identity(self):
        args = _select("js", "dot();" * 16)
        self.assertEqual(analyze(*args)[:2], (16, 16))
        args = _select("js", "if (a&&b&&c&&d) dot(); else dot();", "function draw(a,b,c,d)")
        self.assertEqual(analyze(*args)[:2], (1, 1))
        low, high, evidence, _ = analyze(*args[:-1], args[-1][1:])
        self.assertEqual((low, high), (0, 1))
        self.assertEqual([e["byteOffset"]["start"] for e in evidence if e["role"] == "call"],
                         [args[-1][1].start_byte])
        with self.assertRaises(ValueError):
            analyze(*_select("js", "dot();" + "line();" * 400))

    def test_flags_and_sites(self):
        args = _select("js", "if(a&&b&&c&&d&&e) dot();", "function draw(a,b,c,d,e)")
        with self.assertRaises(ValueError):
            analyze(*args)
        other = _select("js", "dot();")
        for sites in [(), other[-1] * 2, args[-1]]:
            with self.assertRaises(ValueError):
                analyze(*other[:-1], sites)
