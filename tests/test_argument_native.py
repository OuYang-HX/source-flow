"""Native scalar paths only, checked without compiling or executing source."""
import unittest

from evaluation.quality import native_sources
from jstring import Inspector
from tests.test_argument_sources import query


def ask(source, suffix, token="tone"):
    return query(source, token.encode(), file="page."+suffix)


def ends(report):
    return [path["terminal"]["kind"] for path in report["paths"]]


class NativeSources(unittest.TestCase):
    def test_stable_development_inputs(self):
        data = native_sources.inventory()
        first = native_sources.measure(data,"argument_sources")
        other = native_sources.measure(data,"argument_sources",reverse=True)
        self.assertEqual(first["responses"],other["responses"])
        self.assertEqual(first["counts"],dict(closed=34, open=24, unsupported=4, bounded=4))
        self.assertEqual(first["totals"]["routes"],dict(total=88,hit=84,extra=0,missed=4))
        limited = [r for r in first["responses"] if r["scores"]["mark"]=="bounded"]
        self.assertEqual(sum(r["scores"]["edges"]["missed"] for r in limited),28)
        self.assertEqual(first["totals"]["edges"],dict(total=90,hit=62,extra=0,missed=28))
        direct = native_sources.measure(data,"callers")
        self.assertEqual(direct["totals"]["edges"],dict(total=90,hit=90,extra=0,missed=0))

    def test_caller_slot_changes_in_a_same_length_snapshot(self):
        for ext,source in [
            ("c","int draw(int tone){return tone;} int tile(void){int y=4;return draw(y);}"),
            ("cpp","int draw(int tone){return tone;} int tile(){int y=4;return draw(y);}"),
            ("rs","fn draw(tone:i32)->i32{tone} fn tile()->i32{let y=4;draw(y)}"),
            ("go","package ui\nfunc draw(tone int) int {return tone}\nfunc tile() int {y:=4;return draw(y)}"),
        ]:
            file = "tile."+ext
            start = source.index("tone")
            def read(v):
                return v.at(file,start,start+4,facts="argument_sources")["facts"]["argument_sources"]
            initial = Inspector({file:source})
            old = read(initial)
            changed = initial.updated({file:source.replace("draw(y)","draw(3)")})
            new = read(changed)
            self.assertEqual((ends(old),ends(new)),(["literal"],["literal"]))
            self.assertEqual([s["kind"] for s in old["paths"][0]["steps"]],["parameter-argument","copy"])
            self.assertEqual([s["kind"] for s in new["paths"][0]["steps"]],["parameter-argument"])
            self.assertEqual(read(initial),old)

    def test_cpp_pass_by_reference_cannot_be_ignored(self):
        def tile(definition):
            return ask("int draw(int tone){return tone;} "+definition+
                       " int tile(){int y=2; matte(y); return draw(y);}","cpp")
        self.assertTrue(tile("void matte(int n){}")["complete"])
        for decl in ("void matte(int& n){n=4;}", "void matte(const int &n){}", ""):
            row = tile(decl)
            self.assertFalse(row["complete"])
            self.assertNotIn("literal",ends(row))
            self.assertTrue(row["reasons"])

    def test_indirect_storage_never_turns_into_a_fixed_leaf(self):
        for ext,source in [
            ("c","int draw(int tone){return tone;} int tile(void){int y=2; int *p=&y; *p=9;return draw(y);}"),
            ("cpp","int draw(int tone){return tone;} int tile(){int y=7;int &v=y;v=1;return draw(y);}"),
            ("go","package ui\nfunc draw(tone int) int {return tone}\n"
                  "func tile() int { y:=4; k:=&y; *k=8; return draw(y) }"),
            ("rs","fn draw(tone:i32)->i32{tone} fn tile()->i32{let mut y=1;let k=&mut y;*k=2;draw(y)}"),
        ]:
            row = ask(source,ext)
            self.assertFalse(row["complete"])
            self.assertNotIn("literal",ends(row))

    def test_formal_spelling_is_insufficient(self):
        for ext,source in [
            ("go","package ui\ntype int string\nfunc draw(tone int) int {return tone}"),
            ("cpp","int draw(int &tone){return tone;}"),
            ("rs","fn draw(tone:&i32)->i32{*tone}"),
            ("c","#define WIDTH 4\nint draw(int tone){return tone;}"),
            ("go","package ui\nfunc draw(tone string) string {return tone}"),
        ]:
            result = ask(source,ext)
            self.assertFalse(result["complete"],result)
            self.assertFalse(result["paths"],result)

    def test_ordinary_native_scalar_cannot_consume_an_unbounded_call_list(self):
        text = ("int draw(int tone){return tone;} int tile(){int n=2;"+"draw(n);"*33+"return draw(n);}")
        row = ask(text,"cpp")
        self.assertFalse(row["complete"])
        self.assertTrue(row["truncated"])
        self.assertEqual(row["paths"],[])

    def test_plain_resolver_has_no_type_cache(self):
        from jstring.argument_sources import ArgumentSources
        from jstring.callers import Callers
        from jstring.direct_calls import DirectCalls
        from jstring.structure import enclosing
        text = "int draw(int tone){return tone;} int tile(void){return draw(3);}"
        view = Inspector({"a.c":text})
        ev = view.evaluator
        source = ArgumentSources(Callers(ev,DirectCalls(ev),view._unit))
        i = text.index("tone")
        node = ev.exact_node("a.c",i,i+4)
        answer = source.describe("a.c",node,view._unit(enclosing(node),"c"))
        self.assertTrue(answer["complete"], answer)
        self.assertEqual(ends(answer),["literal"])
