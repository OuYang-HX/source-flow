import unittest

from tree_sitter import Language, Parser
import tree_sitter_java

from jstring.decision_errors import Exhausted
from jstring.finite_steps import prepare
from jstring.guard_values import UnmodeledCondition


def drawing(source, check=lambda role, node: None):
    parser = Parser(Language(tree_sitter_java.language()))
    tree = parser.parse(b"class Art {void draw(int shade) {" + source + b"}}")
    body = tree.root_node.named_children[0].child_by_field_name("body").named_children[0].child_by_field_name("body")

    def assertions(node):
        if node.type == "assert_statement":
            yield node
        for child in node.named_children:
            yield from assertions(child)

    def validate(role, node):
        check(role, node)
        if role == "case":
            return int(node.text)

    return prepare(body, list(assertions(body))[-1], validate)


class DrawingTests(unittest.TestCase):
    def test_switch(self):
        plan = drawing(b"switch(shade){case 0: case 1: shade++; default: shade++; break;"
                       b"case 2: return;} assert true;")
        for value, result, count in [(0, "reached", 2), (9, "reached", 1), (2, "return", 0)]:
            writes = []

            def visit(role, node):
                if role == "selector":
                    return value
                writes.append(node.text)

            self.assertEqual(plan.run(visit), result)
            self.assertEqual(writes, [b"shade++"] * count)

    def test_loop(self):
        for update in (b"i++", b"++i", b"i+=1"):
            plan = drawing(b"for(int i=0;i<8;" + update + b"){switch(i){case 1:break;}"
                           b"if(i==4)assert true;}")
            writes = []

            def visit(role, node):
                i = len(writes) - 1
                if role == "statement":
                    writes.append(node.text)
                elif role == "selector":
                    return i
                else:
                    return i < 8 if node.text == b"i<8" else i == 4

            self.assertEqual(plan.run(visit), "reached")
            self.assertEqual(writes, [b"int i=0;"] + [update] * 4)

    def test_exits(self):
        plan = drawing(b"assert true; if(shade>0)return;else while(shade<0){break;} "
                       b"if(shade==0)assert true;")
        for answers, expected in [([False], "aborted"), ([True, True], "return"),
                                  ([True, False, True, False], "bypass")]:
            self.assertEqual(plan.run(lambda *_: answers.pop(0)), expected)
        with self.assertRaises(UnmodeledCondition):
            plan.run(lambda *_: 1)

    def test_limits(self):
        plan = drawing(b"while(shade>0)shade--; assert true;")
        for count in (8, 9):
            values = iter([True] * count + [False])

            def visit(role, node):
                if role == "condition":
                    return next(values)

            if count == 8:
                self.assertEqual(plan.run(visit), "reached")
            else:
                with self.assertRaises(Exhausted):
                    plan.run(visit)
        nested = drawing(b"while(shade>0)while(shade>1)while(shade>2)shade--; assert true;")
        counts = {}

        def repeat(role, node):
            if role == "condition":
                counts[node] = (counts.get(node, 0) + 1) % 9
                return bool(counts[node])

        with self.assertRaisesRegex(Exhausted, "step"):
            nested.run(repeat)
        with self.assertRaises(Exhausted):
            drawing(b"{" * 35 + b"assert true;" + b"}" * 35)

    def test_reject_before_execution(self):
        def check(role, node):
            if role == "statement":
                raise UnmodeledCondition("unexpected paint")

        with self.assertRaisesRegex(UnmodeledCondition, "paint"):
            drawing(b"assert true; if(false)shade=5;", check)
        for source in (b"switch(shade){case 1:break;case 1:return;}", b"break;",
                       b"switch(shade){case 1 -> shade++;}", b"for(;;){continue;}",
                       b"for(shade=0;shade<8;shade++,shade++){}"):
            with self.subTest(source=source), self.assertRaises(UnmodeledCondition):
                drawing(source + b"assert true;")
