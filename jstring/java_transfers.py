"""Bounded Java statement dispatch. The host owns all values and effects."""

from tree_sitter import Node

from .decision_errors import Exhausted, Unsupported
from .model import children


class Observed(Exception):
    """Stop at the selected statement, before any enclosing cleanup."""


class Raised(Exception):
    """An explicit Java exception, distinct from host analysis failures."""

    def __init__(self, name: str, node: Node):
        super().__init__()
        self.name = name
        self.node = node


class _Return(Exception):
    def __init__(self, value):
        super().__init__()
        self.value = value


class _Break(Exception):
    pass


class _Continue(Exception):
    pass


_SIMPLE = {"expression_statement", "local_variable_declaration"}
_LOOPS = {"for_statement", "while_statement", "do_statement"}
_MAX_DEPTH = 48
_MAX_ITERATIONS = 32


def _need(ok):
    if not ok:
        raise Unsupported("unsupported Java control structure")


def _boolean(value):
    _need(type(value) is bool)
    return value


def run(host, frame, body, selected=None):
    """Visit one body. Only Java transfers trigger modeled finally clauses."""
    from .object_paths import _VOID

    _need(isinstance(body, Node) and body.type in {"block", "constructor_body"} and not body.has_error)
    if body.descendant_count > 16_384:
        raise Exhausted("Java control size limit exceeded")
    if selected is not None:
        _need(isinstance(selected, Node) and selected.type in _SIMPLE | {"return_statement"})
    found = False

    def build(stmt, depth, in_loop):
        nonlocal found
        if depth > _MAX_DEPTH:
            raise Exhausted("Java control depth limit exceeded")
        _need(stmt is not None)
        kind = stmt.type
        field = stmt.child_by_field_name
        if stmt == selected:
            _need(not found)
            found = True

        def child(node):
            return build(node, depth + 1, in_loop)

        if kind in {"block", "constructor_body"}:
            # Include anonymous empty statements. An explicit constructor
            # invocation or any unsupported statement must not disappear.
            steps = [child(c) for c in stmt.children if not c.is_extra and c.type not in {"{", "}"}]

            def execute():
                for step in steps:
                    step()

        elif kind == ";":
            def execute():
                pass

        elif kind in _SIMPLE:
            def execute():
                host.simple(frame, stmt)
                if stmt == selected:
                    raise Observed()

        elif kind == "return_statement":
            values = children(stmt)
            _need(len(values) <= 1)

            def execute():
                result = host.expr(frame, values[0]) if values else _VOID
                if stmt == selected:
                    raise Observed()
                raise _Return(result)

        elif kind == "throw_statement":
            _need(len(children(stmt)) == 1)

            def execute():
                raised = host.thrown(frame, stmt)
                _need(isinstance(raised, Raised))
                raise raised

        elif kind in {"break_statement", "continue_statement"}:
            _need(in_loop and not children(stmt))

            def execute():
                if kind == "break_statement":
                    raise _Break()
                raise _Continue()

        elif kind == "if_statement":
            condition = field("condition")
            _need(condition)
            yes = child(field("consequence"))
            no = child(field("alternative")) if field("alternative") else None

            def execute():
                if _boolean(host.expr(frame, condition)):
                    yes()
                elif no is not None:
                    no()

        elif kind in _LOOPS:
            _need(all(len(stmt.children_by_field_name(key)) <= 1 for key in ("init", "update")))
            init, condition, update = field("init"), field("condition"), field("update")
            _need(kind == "for_statement" or condition is not None)
            declare = child(init) if init and init.type == "local_variable_declaration" else None
            iteration_body = build(field("body"), depth + 1, True)

            def execute():
                if declare:
                    declare()
                elif init:
                    host.charge()
                    host.effect(frame, init)
                count = 0
                while True:
                    host.charge()
                    if (count or kind != "do_statement") and condition is not None:
                        if not _boolean(host.expr(frame, condition)):
                            return
                    if count >= _MAX_ITERATIONS:
                        raise Exhausted("Java loop iteration limit exceeded")
                    count += 1
                    host.tick(frame, stmt, count)
                    try:
                        iteration_body()
                    except _Break:
                        return
                    except _Continue:
                        pass
                    if update is not None:
                        host.charge()
                        host.effect(frame, update)

        elif kind == "try_statement":
            clauses = children(stmt)
            _need(len(clauses) >= 2 and clauses[0] == field("body") and clauses[0].type == "block")
            attempt = child(clauses[0])
            cleanup = None
            if clauses[-1].type == "finally_clause":
                blocks = children(clauses.pop())
                _need(len(blocks) == 1 and blocks[0].type == "block")
                cleanup = child(blocks[0])
            handlers = []
            for clause in clauses[1:]:
                _need(clause.type == "catch_clause")
                handler = clause.child_by_field_name("body")
                _need(handler and handler.type == "block")
                handlers.append((clause, child(handler)))

            def dispatch():
                try:
                    attempt()
                except Raised as raised:
                    for clause, handler in handlers:
                        if _boolean(host.handles(frame, clause, raised)):
                            host.bind_catch(frame, clause, raised)
                            handler()
                            return
                    raise

            def execute():
                # A Python finally would also run for Observed and host failures.
                try:
                    dispatch()
                except (Raised, _Return, _Break, _Continue):
                    if cleanup is not None:
                        cleanup()
                    raise
                if cleanup is not None:
                    cleanup()

        else:
            raise Unsupported("unsupported Java statement")

        def charged():
            host.charge()
            execute()

        return charged

    entry = build(body, 0, False)
    _need(selected is None or found)
    try:
        entry()
    except _Return as result:
        return result.value
    return _VOID
