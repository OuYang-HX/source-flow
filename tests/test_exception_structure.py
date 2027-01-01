"""Java syntax examples from a drawing classroom."""

import unittest

from tree_sitter import Parser

from jstring.exception_structure import inspect_exception
from jstring.languages import grammar


def _nodes(body, kind, clause=""):
    source = f"class Studio {{ void paint() {clause} {{ {body} }} }}"
    root = Parser(grammar("java")).parse(source.encode()).root_node
    if root.has_error:
        raise AssertionError(root)
    pending = [root]
    found = []
    while pending:
        node = pending.pop()
        if node.type == kind:
            found.append(node)
        pending.extend(reversed(node.named_children))
    if not found:
        raise AssertionError(kind)
    return found


def _events(node):
    result = []
    inspect_exception(node, lambda *args: result.append(args))
    return result


class ExceptionStructureTest(unittest.TestCase):
    def test_catch_evidence(self):
        body = "try {} catch (final InkError | java.lang.NullPointerException mark) { /* ink */ ; ; }"
        node, = _nodes(body, "catch_clause")
        empty, null = _events(node)
        self.assertEqual(empty, ("emptyCatch", node, node.child_by_field_name("body")))
        self.assertEqual(null[:2], ("nullCatch", node))
        self.assertEqual(null[2].text, b"java.lang.NullPointerException")
        self.assertEqual(_events(node.parent), [])

    def test_catch_spelling_and_nonempty_blocks(self):
        for spelling in ("Exception", "Throwable", "java.lang.Exception", "java . lang . Throwable"):
            node, = _nodes("try {} catch (" + spelling + " ink) { int shade = 2; }", "catch_clause")
            event, = _events(node)
            self.assertEqual(event[:2], ("genericCatch", node))
            self.assertEqual(event[2].text, spelling.encode())
        node, = _nodes("try {} catch (art.Exception ink) { {} }", "catch_clause")
        self.assertEqual(_events(node), [])
        node, = _nodes("try {} catch (NullPointerException ink) { // chalk\n }", "catch_clause")
        self.assertEqual([e[0] for e in _events(node)], ["emptyCatch", "nullCatch"])

    def test_declared_and_created_types(self):
        node, = _nodes("", "throws", "throws InkError, Exception, java.lang.Throwable")
        events = _events(node)
        self.assertEqual([e[:2] for e in events], [("genericThrows", node)] * 2)
        self.assertEqual([e[2].text for e in events], [b"Exception", b"java.lang.Throwable"])
        for expr in ('new Exception()', 'new java.lang.Throwable("chalk")'):
            node, = _nodes("throw " + expr + ";", "throw_statement")
            event, = _events(node)
            self.assertEqual(event[:2], ("genericThrow", node))
            self.assertEqual(event[2].text, expr.split("(")[0][4:].encode())
        for expr in ("ink", "new art.Exception()", "new InkError(new Exception())",
                     "new NullPointerException()"):
            node, = _nodes("throw " + expr + ";", "throw_statement")
            self.assertEqual(_events(node), [])

    def test_return_scope(self):
        body = """try { return; } finally {
            Runnable brush = () -> { return; };
            class Ink { void draw() { return; } }
            Object pad = new Object() { void show() { return; } };
            if (ready) { return; }
        }"""
        *others, direct = _nodes(body, "return_statement")
        self.assertEqual(len(others), 4)
        for node in others:
            self.assertEqual(_events(node), [])
        event, = _events(direct)
        self.assertEqual(event[:2], ("returnInFinally", direct))
        self.assertEqual(event[2].type, "finally_clause")

    def test_scope_and_work_limits(self):
        body = "try {} finally {" + "{" * 70 + "return;" + "}" * 70 + "}"
        node, = _nodes(body, "return_statement")
        self.assertEqual(_events(node), [("uncertainException", node)])
        body = "try {} catch (Exception ink) {" + ";" * 150 + "}"
        node, = _nodes(body, "catch_clause")
        self.assertEqual(_events(node), [("uncertainException", node)])
        clause = "throws Exception, " + ", ".join(f"Ink{i}" for i in range(16))
        node, = _nodes("", "throws", clause)
        self.assertEqual(_events(node), [("uncertainException", node)])
