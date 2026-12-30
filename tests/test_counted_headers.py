import unittest

from tree_sitter import Parser

from jstring.counted_headers import parse_header
from jstring.decision_errors import Unsupported
from jstring.languages import grammar


_LANGS = ("java", "javascript", "typescript", "tsx", "arkts", "go", "c", "cpp")


def _loop(lang, comparison="idx_2 < end", update="idx_2++", declaration=None, body="{}"):
    if lang == "go":
        declaration = declaration or "idx_2 := 0"
        source = f"package x\nfunc f() {{ for {declaration}; {comparison}; {update} {body}\n}}"
    else:
        if lang == "java":
            wrapper = "class X { void f() { %s } }"
        elif lang in ("c", "cpp"):
            wrapper = "void f() { %s }"
        else:
            wrapper = "function f() { %s }"
        kind = "int" if lang in ("java", "c", "cpp") else "let"
        declaration = declaration or f"{kind} idx_2 = 0"
        source = wrapper % f"for ({declaration}; {comparison}; {update}) {body}"
    root = Parser(grammar(lang)).parse(source.encode()).root_node
    pending = [root]
    while pending:
        node = pending.pop()
        if node.type == "for_statement":
            return node
        pending.extend(node.named_children)
    raise AssertionError("missing test loop")


class CountedHeaders(unittest.TestCase):
    def test_ranges(self):
        for lang in _LANGS:
            for update in ["idx_2++", "idx_2 /*step*/ += 1"] + ([] if lang == "go" else ["++idx_2"]):
                for op, bound in [("<", "end"), ("<=", "12"), ("<", "0")]:
                    with self.subTest(lang=lang, update=update, op=op, bound=bound):
                        loop = _loop(lang, f"idx_2 /*cmp*/ {op} {bound}", update)
                        name, stop, inclusive, body = parse_header(lang, loop)
                        self.assertEqual((name.text, stop.text, inclusive, body.text),
                                         (b"idx_2", bound.encode(), op == "<=", b"{}"))

    def test_annotations(self):
        for lang in ("typescript", "tsx", "arkts"):
            parse_header(lang, _loop(lang, declaration="let idx_2: number = 0"))
            with self.assertRaises(Unsupported):
                parse_header(lang, _loop(lang, declaration="let idx_2: any = 0"))

    def test_reject(self):
        for lang in _LANGS:
            kind = "int" if lang in ("java", "c", "cpp") else "let"
            declarations = (["idx_2, j := 0, 0", "idx_2 := 1", "idx_2 = 0"] if lang == "go"
                            else [f"{kind} idx_2 = 0, j = 0", f"{kind} idx_2 = 1",
                                  ("long" if kind == "int" else "var") + " idx_2 = 0"])
            cases = [dict(declaration=d) for d in declarations]
            cases.extend(dict(comparison=c) for c in (
                "other < end", "idx_2 > end", "idx_2 < idx_2", "idx_2 < end+1",
                "idx_2 < 0x10", "idx_2 < 012", "idx_2 < obj.end", "idx_2 < é"))
            cases.extend(dict(update=u) for u in (
                "idx_2--", "other++", "idx_2 += 2", "idx_2 -= 1", "idx_2 = idx_2 + 1"))
            if lang != "go":
                cases.append(dict(body="run();"))
            for case in cases:
                with self.subTest(lang=lang, case=case), self.assertRaises(Unsupported):
                    parse_header(lang, _loop(lang, **case))

    def test_invalid_and_multiple_updates(self):
        for lang in _LANGS:
            with self.subTest(lang=lang), self.assertRaises(Unsupported):
                parse_header(lang, _loop(lang, body="{ x = ; }"))
            if lang != "go":
                with self.subTest(lang=lang), self.assertRaises(Unsupported):
                    parse_header(lang, _loop(lang, update="idx_2++, j++"))
