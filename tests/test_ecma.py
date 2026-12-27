import unittest

import tree_sitter_arkts
import tree_sitter_javascript
import tree_sitter_typescript
from tree_sitter import Language, Parser

from jstring.ecma import evaluate

LANGUAGES = {
    "javascript": tree_sitter_javascript.language,
    "typescript": tree_sitter_typescript.language_typescript,
    "tsx": tree_sitter_typescript.language_tsx,
    "arkts": tree_sitter_arkts.language,
}


def selected(src, lang="javascript"):
    """Preserve exact UTF-8 byte spans for every marked expression."""
    data = bytearray()
    ranges = []
    for index, part in enumerate(src.split("«")):
        if index:
            expr, part = part.split("»")
            start = len(data)
            data.extend(expr.encode())
            ranges.append((start, len(data)))
        data.extend(part.encode())
    root = Parser(Language(LANGUAGES[lang]())).parse(bytes(data)).root_node
    assert not root.has_error, root
    targets = [root.named_descendant_for_byte_range(*span) for span in ranges]
    assert [(n.start_byte, n.end_byte) for n in targets] == ranges
    result = evaluate(root, targets[::-1], lang)
    return [result[node] for node in targets]


class EcmaTests(unittest.TestCase):
    def test_local_strings_all_languages(self):
        for language in LANGUAGES:
            with self.subTest(language=language):
                src = '''function render() {
                    const first = "收件", copy = first;
                    let title = copy; title += '箱';
                    show(«title»); show(«`【${title}】`»); title = "已读"; show(«title»);
                }'''
                self.assertEqual([v.values for v in selected(src, language)],
                                 [("收件箱",), ("【收件箱】",), ("已读",)])

    def test_arkui_builder(self):
        src = '''const prefix: string = "今天"
        @Entry
        @Component
        struct Page {
            @State subtitle: string = "动态"
            build() {
                Column() {
                    Text(«prefix + "！"»).fontSize(18)
                    Text(«this.subtitle»)
                }
            }
        }'''
        first, second = selected(src, "arkts")
        self.assertEqual(first.values, ("今天！",))
        self.assertEqual(second.kind, "unknown")

    def test_typescript_and_tsx(self):
        src = '''export const t: string = 'News';
        class Page { draw() {
            const title = t as string; show(«title!»);
            show(«<string>title»);
        }}'''
        self.assertEqual([v.values for v in selected(src, "typescript")], [("News",), ("News",)])
        jsx = '''const t = 'UI'; const Page = () => <span>{«t + ' text'»}</span>;'''
        self.assertEqual(selected(jsx, "tsx")[0].values, ("UI text",))

    def test_branch_values(self):
        vals = selected('''var title = "Home";
            if (small) {title = "Mini"} else {title = "Full"}
            show(«title»); show(«flag ? "Yes" : "No"»);
            if (flag) title = read(); show(«title»);
            title = 'Done'; if (false) title='Other'; show(«title»);
        ''')
        self.assertEqual(vals[0].kind, "finite")
        self.assertCountEqual(vals[0].values, ["Mini", "Full"])
        self.assertCountEqual(vals[1].values, ["Yes", "No"])
        self.assertEqual(vals[2].kind, "unknown")
        self.assertEqual(vals[3].values, ("Done",))

    def test_early_return(self):
        src = '''function draw(flag) { let t = "A"; if (flag) return; else t = "B"; show(«t»); }'''
        self.assertEqual(selected(src)[0].values, ("B",))

    def test_parameter_overwrite_and_class_name(self):
        src = '''function f(t) {show(«t»); t = "new"; show(«t»);}
            const t = 'old'; const Page = class t {
                field = «t»;
                render(){ show(«t»); }
            };'''
        self.assertEqual([v.values for v in selected(src)], [(), ("new",), (), ()])

    def test_scope_and_hoisting(self):
        src = '''const title = "Outer";
            function draw() {
                show(«title»);
                { show(«title»); let title = 'Block'; show(«title»); }
                show(«title»);
            }
            function other(title) { show(«title»); }
            function later() { show(«title»); var title = "Later"; show(«title»); }
            const f = ({title}) => show(«title»);'''
        self.assertEqual([v.values for v in selected(src)],
                         [("Outer",), (), ("Block",), ("Outer",), (), (), ("Later",), ()])

    def test_no_stale_values(self):
        for src in (
            'let t="x"; function change() {t = "y"} change(); show(«t»);',
            'let t="x"; while (flag) {t = read()} show(«t»);',
            'let t="x"; if (flag) t = data(); show(«t»);',
            'let t="x"; update(t="y"); show(«t»);',
            'let t="x"; t++; show(«t»);',
            'let t="x"; ({t}=data); show(«t»);',
            'let t="x"; show(«`${t} ${read()}`»);',
            'let t="x"; show(«translate`hello`»);',
            'const t="x"; const draw = t => show(«t»);',
            r'const t="x"; function f(\u0074){show(«t»);}',
        ):
            with self.subTest(src=src):
                self.assertEqual(selected(src)[0].kind, "unknown")

    def test_escapes(self):
        src = r'''const page = "\u{1F44B}\x41\n"; show(«page + '\u4F60'»); show(«`\$`»);'''
        vals = selected(src)
        self.assertEqual(vals[0].values, ("👋A\n你",))
        self.assertEqual(vals[1].values, ("$",))

    def test_empty_and_limits(self):
        self.assertEqual(selected("show(«''»);")[0].values, ("",))
        self.assertEqual(selected('show(«"' + "a" * 4097 + '"»);')[0].kind, "unknown")
        expr = " + ".join('(flag ? "a" : "b")' for _ in range(4))
        self.assertEqual(selected("show(«" + expr + "»);")[0].kind, "unknown")
