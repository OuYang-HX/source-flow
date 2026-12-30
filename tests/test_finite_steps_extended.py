import unittest

from tree_sitter import Language, Parser
import tree_sitter_java

from jstring.decision_errors import Exhausted
from jstring.finite_steps import prepare
from jstring.guard_values import UnmodeledCondition


def plan(source, **options):
    parser = Parser(Language(tree_sitter_java.language()))
    tree = parser.parse(b"class Count {void count(int i) {" + source + b"}}")
    method = tree.root_node.named_children[0].child_by_field_name("body").named_children[0]
    body = method.child_by_field_name("body")

    def locate(node):
        if node.type == "assert_statement":
            return node
        for item in node.named_children:
            if (target := locate(item)) is not None:
                return target

    def validate(role, node):
        if role == "case":
            return int(node.text)

    return prepare(body, locate(body), validate, **options)


class ExtendedTests(unittest.TestCase):
    def test_opt_in_and_scope(self):
        for source in (b"do i++; while(false);", b"while(false) continue;"):
            with self.assertRaises(UnmodeledCondition):
                plan(source + b"assert true;")
        for source in (b"continue;", b"switch(i){default:continue;}",
                       b"while(false)continue outer;", b"do break outer; while(false);",
                       b"while(false){} switch(i){default:continue;}", b"outer: while(false){}"):
            with self.subTest(source=source), self.assertRaises(UnmodeledCondition):
                plan(b"assert true;" + source, extended=True)

    def test_switch_continue_and_for_update(self):
        walk = plan(b"for(;i<3;i++){switch(i){case 0:continue; case 1:break;"
                    b"default:return;} assert true;}", extended=True)
        events = []
        i = 0

        def visit(role, node):
            nonlocal i
            if role == "condition":
                return i < 3
            if role == "selector":
                return i
            events.append(node.text)
            i += 1

        result = walk.run(visit, jump=lambda role, n: events.append((role, n.text)),
                          target_visit=lambda: events.append("target") is None)
        self.assertEqual(result, "return")
        self.assertEqual(events, [("continue", b"continue;"), b"i++", ("break", b"break;"),
                                  "target", b"i++", ("return", b"return;")])

    def test_do_observation_and_exit(self):
        walk = plan(b"do {assert true; continue; } while(i>0);", extended=True)
        self.assertEqual(walk.run(None), "reached")
        self.assertEqual(walk.run(None, target_visit=lambda: False), "aborted")
        for limit in (1, 8, 9):
            events = []

            def run():
                return walk.run(lambda *_: events.append("test") is None and len(events) < limit * 3,
                                jump=lambda role, n: events.append(role),
                                target_visit=lambda: events.append("target") is None)

            if limit == 9:
                with self.assertRaisesRegex(Exhausted, "iteration"):
                    run()
            else:
                self.assertEqual(run(), "bypass")
            self.assertEqual(events, ["target", "continue", "test"] * min(limit, 8))

    def test_nearest_loop(self):
        walk = plan(b"while(i>0){do {break;} while(true); continue; } assert true;", extended=True)
        answers = iter((True, False))
        jumps = []
        self.assertEqual(walk.run(lambda *_: next(answers),
                                  jump=lambda role, n: jumps.append(role)), "reached")
        self.assertEqual(jumps, ["break", "continue"])
