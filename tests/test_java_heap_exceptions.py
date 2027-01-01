"""Local Java syntax with a mock heap host and real declaration lookup."""

from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from tree_sitter import Parser

from jstring.decision_errors import Exhausted, Unsupported
from jstring.java_heap_exceptions import JavaExceptions
from jstring.java_transfers import Raised
from jstring.languages import grammar
from jstring.symbols import Symbols


def _lesson(body, *, prefix="", fields=""):
    source = f"{prefix} class Studio {{ {fields} void paint() {{ {body} }} }}"
    root = Parser(grammar("java")).parse(source.encode()).root_node
    if root.has_error:
        raise AssertionError(root)
    nodes = {}
    todo = [root]
    while todo:
        node = todo.pop()
        nodes.setdefault(node.type, []).append(node)
        todo.extend(reversed(node.named_children))
    method, = nodes["method_declaration"]
    index = Symbols({"Studio.java": root})
    frame = SimpleNamespace(file="Studio.java", owner=index.owner("Studio.java", method),
                            unit=SimpleNamespace(node=method), values={}, binding=lambda node: None)
    host = JavaExceptions()
    host.index = SimpleNamespace(base=index)
    host.event = Mock()
    return host, frame, nodes


def _read(expr, **scope):
    host, frame, nodes = _lesson(expr + ";", **scope)
    return host.parse_integer(frame, nodes["method_invocation"][0])


class JavaHeapExceptionsTest(TestCase):
    def test_ordered_handlers_and_rethrow(self):
        host, frame, nodes = _lesson("""
            try { throw new java.lang.NumberFormatException("ink"); }
            catch (NullPointerException ink) {}
            catch (ArithmeticException | IllegalArgumentException tone) { throw tone; }
        """)
        original, again = nodes["throw_statement"]
        first, second = nodes["catch_clause"]
        raised = host.thrown(frame, original)
        self.assertEqual((raised.name, raised.node), ("NumberFormatException", original))
        self.assertFalse(host.handles(frame, first, raised))
        self.assertTrue(host.handles(frame, second, raised))
        host.bind_catch(frame, second, raised)
        alias = nodes["catch_formal_parameter"][1].child_by_field_name("name")
        self.assertIs(frame.values[alias], raised)
        host.event.assert_called_once_with(frame, second, "catch", raised.name)
        self.assertIs(host.thrown(frame, again), raised)
        frame.binding = lambda node: alias
        self.assertIs(host.thrown(frame, again), raised)
        frame.values[alias] = None
        with self.assertRaises(Unsupported):
            host.thrown(frame, again)

    def test_platform_null_and_error(self):
        for expr, name, matches in (("null", "NullPointerException", True),
                                    ("new AssertionError()", "AssertionError", False)):
            host, frame, nodes = _lesson("try { throw " + expr + "; } catch (Exception e) {}")
            raised = host.thrown(frame, nodes["throw_statement"][0])
            self.assertEqual(raised.name, name)
            self.assertIs(host.handles(frame, nodes["catch_clause"][0], raised), matches)

    def test_unproved_exception(self):
        for expr in ("ink", "new Ink()", "new Error(tint())", "new Error() {}"):
            host, frame, nodes = _lesson("throw " + expr + ";")
            with self.assertRaises(Unsupported):
                host.thrown(frame, nodes["throw_statement"][0])
        host, frame, nodes = _lesson("try { throw null; } catch (NullPointerException | Ink e) {}")
        raised = host.thrown(frame, nodes["throw_statement"][0])
        with self.assertRaises(Unsupported):
            host.handles(frame, nodes["catch_clause"][0], raised)
        host, frame, nodes = _lesson("throw new Exception();", prefix="class Exception {}")
        with self.assertRaises(Unsupported):
            host.thrown(frame, nodes["throw_statement"][0])

    def test_integer_limits_and_signs(self):
        for args, expected in (('"2147483647"', 2147483647), ('"-2147483648"', -2147483648),
                               ('"+0"', 0), ('"-80000000", 16', -2147483648),
                               ('"+aF", 16', 175), ('"Z", 36', 35), ('"101", 2', 5)):
            self.assertEqual(_read("java.lang.Integer.parseInt(" + args + ")"), expected)
        self.assertEqual(_read('Integer.parseInt("' + "0" * 1024 + '")'), 0)
        with self.assertRaises(Exhausted):
            _read('Integer.parseInt("' + "0" * 1025 + '")')

    def test_invalid_digits_transfer(self):
        for args in ('""', '"+"', '"-"', '" 1"', '"1_0"', '"2", 2', '"2147483648"',
                     '"-2147483649"', '"80000000", 16', '"-80000001", 16'):
            with self.subTest(args=args), self.assertRaises(Raised) as caught:
                _read("Integer.parseInt(" + args + ")")
            self.assertEqual(caught.exception.name, "NumberFormatException")
            self.assertEqual(caught.exception.node.type, "method_invocation")

    def test_unconfirmed_parser_or_arguments(self):
        self.assertIs(_read('Brush.tint("3")'), NotImplemented)
        self.assertIs(_read('Brush.parseInt("3")'), NotImplemented)
        for args in ('"３"', r'"\t"', '"2", 1', '"2", 37', '"2", base', 'shade()', 'null'):
            with self.subTest(args=args), self.assertRaises(Unsupported):
                _read("Integer.parseInt(" + args + ")")
        for opts in (dict(prefix="import art.Integer;"), dict(fields="int Integer;"),
                     dict(fields="class Integer {}"), dict(prefix="import art.*;")):
            with self.assertRaises(Unsupported):
                _read('Integer.parseInt("3")', **opts)
        with self.assertRaises(Unsupported):
            _read('int Integer = 2; Integer.parseInt("3")')
        with self.assertRaises(Unsupported):
            _read('java.lang.Integer.parseInt("3")', fields="int java;")
