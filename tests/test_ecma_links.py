"""Cross-file UI strings. No filesystem access, compiler, or JS runtime."""
import unittest

from tree_sitter import Parser

from jstring.ecma import Index
from jstring.languages import detect, grammar


def fixture(src, files=None, *, entry="ui/Panel.ts"):
    buf = bytearray()
    ranges = []
    for i, section in enumerate(src.split("«")):
        if i:
            expression, section = section.split("»")
            start = len(buf)
            buf.extend(expression.encode())
            ranges.append((start, len(buf)))
        buf.extend(section.encode())
    bases = {entry: bytes(buf)}
    bases.update({f: s.encode() for f, s in (files or {}).items()})
    languages = {key: detect(key) for key in bases}
    roots = {f: Parser(grammar(languages[f])).parse(data).root_node for f, data in bases.items()}
    assert not roots[entry].has_error, roots[entry]
    roots = {f: n for f, n in roots.items() if not n.has_error}
    targets = [roots[entry].named_descendant_for_byte_range(*r) for r in ranges]
    assert [(n.start_byte, n.end_byte) for n in targets] == ranges
    return Index(roots, languages), targets


def values(src, files=None, *, entry="ui/Panel.ts"):
    index, nodes = fixture(src, files, entry=entry)
    result = index.evaluate(entry, nodes[::-1])
    return [result[node].values for node in nodes]


LIB = '''const prefix = "今日";
export const title = prefix + "简报";
export function badge(t) { return "【" + t + "】"; }
export const join = (a, b) => `${a}/${b}`;
export const header = t => badge(join(prefix, t));
'''


class EcmaLinksTests(unittest.TestCase):
    def test_named_and_namespace(self):
        src = '''import {title as heading, badge} from "../text/lib";
                 import * as names from "../text/lib";
                 const prefix = "Other";
                 function render() {
                     const copy = heading;
                     caption(«badge(copy)»); caption(«names.title»);
                     caption(«names.header("收藏")»);
                 }'''
        self.assertEqual(values(src, {"text/lib.ts": LIB}),
                         [("【今日简报】",), ("今日简报",), ("【今日/收藏】",)])

    def test_tsx_and_jsx(self):
        src = '''import {badge, title} from "./lib.js";
                 const Page = () => <b>{«badge(title)»}</b>;'''
        for path in ("ui/Panel.tsx", "ui/Panel.jsx"):
            with self.subTest(path=path):
                self.assertEqual(values(src, {"ui/lib.js": LIB}, entry=path), [("【今日简报】",)])

    def test_arkts(self):
        lib = '''export const title: string = "今日";
                 export function badge(t: string): string { return "【" + t + "】"; }'''
        src = '''import { title as heading, badge } from "./texts";
            @Entry
            @Component
            struct Page {
                @State subtitle: string = "动态"
                build() {
                    Column() {
                        Text(«badge(heading)»).fontSize(18)
                        Text(«badge(this.subtitle)»)
                    }
                }
            }'''
        self.assertEqual(values(src, {"ui/texts.ets": lib}, entry="ui/Panel.ets"), [("【今日】",), ()])

    def test_default_and_named_exports(self):
        src = '''import frame, {caption as copy} from "./titles";
                 show(«frame(copy)»);'''
        for export in (
            'export default function frame(s: string): string {return "[" + s + "]";}',
            'export default function (s: string) {return "[" + s + "]";}',
            'export default (s: string) => "[" + s + "]";',
            'const frame = (s: string) => "[" + s + "]"; export default frame;',
            'const frame = (s: string) => "[" + s + "]"; export {frame as default};',
        ):
            with self.subTest(export=export):
                lib = 'const t = "Page"; export {t as caption};' + export
                self.assertEqual(values(src, {"ui/titles/index.ts": lib}), [("[Page]",)])
        self.assertEqual(values('import title from "./lib"; show(«title»);',
                                {"ui/lib.ts": 'export default "UI";'}), [("UI",)])

    def test_local_and_arguments(self):
        src = '''show(«brackets("Home")»);
            function brackets(t) {return "["+t+"]";}
            const add = t => brackets(t + "!");
            function draw(label) {
                show(«add("One")»); show(«add(label)»); show(«add("Two")»);
                show(«add(flag ? "Win" : "Tab")»);
            }'''
        self.assertEqual(values(src, entry="page.js"),
                         [("[Home]",), ("[One!]",), (), ("[Two!]",), ("[Win!]", "[Tab!]")])

    def test_shadowing(self):
        src = '''import {title, badge} from "./lib";
            import * as names from "./lib";
            function one(title: string) { show(«badge(title)»); }
            function two(badge) { show(«badge("hi")»); }
            function three(names) { show(«names.title»); }
            function four() {
                { const title = "Here"; show(«badge(title)»); }
                show(«badge(title)»);
                { show(«badge(title)»); const badge = read(); }
            }'''
        self.assertEqual(values(src, {"ui/lib.ts": LIB}),
                         [(), (), (), ("【Here】",), ("【今日简报】",), ()])

    def test_nested_wrappers_and_implicit_arguments(self):
        src = '''const arguments = "outer";
            function test() { return arguments; }
            show(«test()»);
            function draw(t) {
                const prefix = "UI";
                function pair(s) {return prefix + "/" + s;}
                const frame = s => "[" + pair(s) + "]";
                show(«frame("badge")»); show(«frame(t)»);
                let suffix = "X"; const dynamic = s => s + suffix;
                suffix = "Y"; show(«dynamic("badge")»);
            }'''
        self.assertEqual(values(src, entry="app.js"), [(), ("[UI/badge]",), (), ()])

    def test_module_constant_and_mutable_local_have_distinct_scopes(self):
        src = '''const title = "Today";
            function draw(){let title; title = "Local"; show(«title»);}
            function label(t){return title + t;}
            show(«label("!")»);'''
        self.assertEqual(values(src), [("Local",), ("Today!",)])

    def test_snapshot_cache_isolation(self):
        src = '''import {header} from './lib';
                 show(«header("One")»); show(«header("Two")»);'''
        one, queries = fixture(src, {"ui/lib.ts": LIB})
        two, others = fixture(src, {"ui/lib.ts": LIB.replace("今日", "日报")})
        for index, nodes, prefix in [(one, queries, "今日"), (two, others, "日报"), (one, queries, "今日")]:
            self.assertEqual(index.evaluate("ui/Panel.ts", nodes[1:])[nodes[1]].values, (f"【{prefix}/Two】",))
            self.assertEqual(index.evaluate("ui/Panel.ts", nodes[:1])[nodes[0]].values, (f"【{prefix}/One】",))

    def test_missing_ambiguous_and_invalid(self):
        for files in ({}, {"ui/lib.ts": LIB, "ui/lib.js": LIB},
                      {"ui/lib.ts": LIB, "ui/lib.js": "const {"},
                      {"ui/lib.ts": LIB, "ui/./lib.ts": LIB},
                      {"ui/lib.ts": LIB, "ui/lib/index.ts": LIB},
                      {"ui/lib.ts": 'const title = "Not exported";'},
                      {"ui/lib.ts": 'export let title = "Mutable";'},
                      {"ui/lib.ts": 'export const title="A"; export const title="B";'}):
            with self.subTest(files=list(files)):
                self.assertEqual(values('import {title} from "./lib"; show(«title»);', files), [()])
        self.assertEqual(values('import {title} from "lib"; show(«title»);', {"ui/lib.ts": LIB}), [()])
        self.assertEqual(values('import type {title} from "./lib"; show(«title»);', {"ui/lib.ts": LIB}), [()])

    def test_cycles_and_unknowns(self):
        src = 'import {title} from "./a"; show(«title»);'
        a = '''import {other} from "./b"; export const title = "A" + other;'''
        b = '''import {title} from "./a"; export const other = title;'''
        self.assertEqual(values(src, {"ui/a.ts": a, "ui/b.ts": b}), [()])
        for fn in (
            'function frame(t) { return frame(t); }',
            'function frame(t) { return frame("x" + t); }',
            'function frame(t) { let s = t; return s; }',
            'function frame(t) { return (t="B") ? t : t; }',
            'async function frame(t) { return t; }',
            'function frame(t = "A") { return t; }',
            'function frame(t: string):string; function frame(t: string){return t;}',
            'function frame(t) {return t;} frame = other;',
            'function frame(t) {return read(t);}',
            'function frame(t) {return "fixed"}',
        ):
            with self.subTest(fn=fn):
                arg = "read()" if "fixed" in fn else '"A"'
                self.assertEqual(values(fn + "show(«frame(" + arg + ")»);"), [()])
