"""Drive inert Java statement trees with a recording host, never a JVM."""

from unittest import TestCase

from tree_sitter import Parser

from jstring.decision_errors import Exhausted, Unsupported
from jstring.direct_calls import Unresolved
from jstring.java_transfers import Observed, Raised, run
from jstring.languages import grammar
from jstring.object_paths import _VOID


def _body(source, *, constructor=False):
    head = "Studio()" if constructor else "Object paint()"
    data = ("class Studio { " + head + " { " + source + " } }").encode()
    root = Parser(grammar("java")).parse(data).root_node
    if root.has_error:
        raise AssertionError(root)
    member = root.named_child(0).child_by_field_name("body").named_child(0)
    return member.child_by_field_name("body")


def _selected(body, text):
    start = body.start_byte + body.text.index(text.encode())
    return body.named_descendant_for_byte_range(start, start + len(text.encode()))


class _Host:
    def __init__(self, flags=(), failure=None):
        self.flags = iter(flags)
        self.failure = failure
        self.log = []
        self.charges = 0

    def charge(self):
        self.charges += 1

    def simple(self, frame, stmt):
        self.log.append(stmt.text)
        if self.failure is not None and stmt.text == b"mix();":
            raise self.failure

    def expr(self, frame, expr):
        if expr.type in {"parenthesized_expression", "identifier"}:
            return next(self.flags)
        self.log.append(expr.text)
        return expr.text

    def effect(self, frame, expr):
        self.log.append(expr.text)

    def thrown(self, frame, stmt):
        return Raised(stmt.named_child(0).text.decode(), stmt)

    def handles(self, frame, clause, raised):
        return raised.name.encode() in clause.named_child(0).text

    def bind_catch(self, frame, clause, raised):
        self.log.append(("catch", raised.name))

    def tick(self, frame, loop, iteration):
        self.log.append((loop.type, iteration))


class JavaTransfersTest(TestCase):
    def test_cleanup_on_return_and_override(self):
        host = _Host()
        value = run(host, {}, _body("try { return 1; } finally { dry(); return 2; }"))
        self.assertEqual(value, b"2")
        self.assertEqual(host.log, [b"1", b"dry();", b"2"])
        with self.assertRaises(Raised) as caught:
            run(_Host(), {}, _body("try { return 3; } finally { throw Spill; }"))
        self.assertEqual(caught.exception.name, "Spill")
        self.assertEqual(caught.exception.node.text, b"throw Spill;")

    def test_handler_throw_goes_to_outer_handler_after_cleanup(self):
        host = _Host()
        body = _body("""
            try {
                try { throw Smudge; }
                catch (Dust d) { brush(); }
                catch (Smudge s) { throw Spill; }
                catch (Spill p) { wipe(); }
                finally { dry(); }
            } catch (Spill p) { wash(); } finally { hang(); }
        """)
        self.assertIs(run(host, {}, body), _VOID)
        self.assertEqual(host.log, [("catch", "Smudge"), b"dry();", ("catch", "Spill"),
                                    b"wash();", b"hang();"])

    def test_observation_and_host_failures_skip_cleanup(self):
        for mark in ("mix();", "return 7;"):
            host = _Host()
            body = _body("try { mix(); return 7; } finally { dry(); }")
            with self.assertRaises(Observed):
                run(host, {}, body, _selected(body, mark))
            self.assertEqual(host.log, [b"mix();"] if mark == "mix();" else [b"mix();", b"7"])
        for error in (Unsupported, Exhausted, Unresolved):
            host = _Host(failure=error("unavailable"))
            with self.assertRaises(error):
                run(host, {}, _body("try { mix(); } finally { return 1; }"))
            self.assertEqual(host.log, [b"mix();"])

    def test_for_continue_and_cleanup_break(self):
        # Each round tests ready, skip, stop. The second cleanup overrides continue.
        host = _Host([True, True, False, True, True, True])
        body = _body("""
            for (int dot = 0; ready; dot++) {
                try { if (skip) continue; break; }
                finally { if (stop) break; dry(); }
            }
        """)
        self.assertIs(run(host, {}, body), _VOID)
        self.assertEqual(host.log, [b"int dot = 0;", ("for_statement", 1), b"dry();",
                                    b"dot++", ("for_statement", 2)])
        host = _Host([False])
        run(host, {}, _body("for (dot = 0; ready; dot++) { dab(); }"))
        self.assertEqual(host.log, [b"dot = 0"])

    def test_do_continue_and_nested_break(self):
        host = _Host([True, False])
        body = _body("do { while (ready) { break; } continue; } while (again); finish();")
        self.assertIs(run(host, {}, body), _VOID)
        self.assertEqual(host.log, [("do_statement", 1), ("while_statement", 1), b"finish();"])
        host = _Host()
        self.assertIs(run(host, {}, _body("ink(); return;", constructor=True)), _VOID)
        self.assertEqual(host.log, [b"ink();"])

    def test_limits_and_unsupported_shapes(self):
        host = _Host([True] * 32 + [False])
        self.assertIs(run(host, {}, _body("while (more) { dab(); }")), _VOID)
        self.assertEqual(host.log.count(b"dab();"), 32)
        self.assertGreater(host.charges, 32)
        with self.assertRaises(Exhausted):
            run(_Host(), {}, _body("try { for (;;) { dab(); } } finally { return 0; }"))
        with self.assertRaises(Exhausted):
            run(_Host(), {}, _body("{" * 55 + "dab();" + "}" * 55))
        for text in ("try (Ink ink = open()) { dab(); }", "switch (tone) { default: break; }",
                     "while (ready) { break outer; }", "for (a = 1, b = 2; more; a++) {}"):
            with self.subTest(source=text), self.assertRaises(Unsupported):
                run(_Host([True]), {}, _body(text))
