"""Closed Java exception transfers and a literal-only integer conversion."""

from .decision_errors import Exhausted, Unsupported
from .exception_routes import _JAVA
from .java_transfers import Raised
from .model import children, text
from .symbols import Owner


def _need(ok):
    if not ok:
        raise Unsupported("unproved Java exception or integer conversion")


def _limit(ok):
    if not ok:
        raise Exhausted("Java exception or integer conversion limit exceeded")


def _one(node):
    _need(node and not node.has_error)
    _limit(node.child_count <= 32)
    items = children(node)
    _need(len(items) == 1)
    return items[0]


def _standard(index, frame, token, name):
    # Include the current method in the symbol query even if the allocation's
    # owner was indexed through a different member of the same class.
    _need(frame.unit and frame.owner.node.parent.type == "program")
    method = frame.unit.node
    _need(method.parent and method.parent.parent == frame.owner.node)
    scope = Owner(frame.owner.qualified_name, frame.owner.node, method)
    _need(index.base._jdk_type(scope, token, name))


def _exception(index, frame, hint):
    _need(hint and hint.type in {"type_identifier", "scoped_type_identifier"})
    _limit(hint.end_byte - hint.start_byte <= 256)
    token = hint.text.decode()
    name = token.removeprefix("java.lang.")
    _need(name in _JAVA)
    _standard(index, frame, token, name)
    return name


def _ancestors(name):
    _need(name in _JAVA)
    while name:
        yield name
        name = _JAVA[name]


def _parameter(clause):
    _need(clause.type == "catch_clause" and not clause.has_error)
    _limit(clause.child_count <= 32)
    items = children(clause)
    _need(len(items) == 2 and items[0].type == "catch_formal_parameter" and items[1].type == "block")
    param = items[0]
    _limit(param.child_count <= 32)
    name = param.child_by_field_name("name")
    _need(name and name.type == "identifier" and not param.child_by_field_name("dimensions"))
    _limit(name.end_byte - name.start_byte <= 256)
    _need(text(name) == name.text.decode() and name.text != b"_")
    return param, name


def _rethrow(frame, expr):
    _limit(expr.end_byte - expr.start_byte <= 256)
    _need(text(expr) == expr.text.decode())
    decl = frame.binding(expr)
    # Plain local indices may omit catch parameters. In that case use only
    # an enclosing handler, never a same-spelled value left by an earlier one.
    current = expr
    for _ in range(64):
        parent = current.parent
        _need(parent and parent.type not in {"method_declaration", "constructor_declaration",
                                             "lambda_expression", "class_body"})
        if parent.type == "catch_clause" and current == parent.child_by_field_name("body"):
            _, name = _parameter(parent)
            if name.text == expr.text:
                _need(decl is None or decl == name)
                raised = frame.values.get(name)
                _need(isinstance(raised, Raised) and raised.name in _JAVA)
                return raised
        current = parent
    raise Exhausted("Java rethrow scope limit exceeded")


def _parse(raw, radix, node):
    negative = raw.startswith(b"-")
    digits = raw[1:] if raw.startswith((b"+", b"-")) else raw
    if not digits:
        raise Raised("NumberFormatException", node)
    maximum = 1 << 31 if negative else (1 << 31) - 1
    total = 0
    for char in digits:
        if 48 <= char <= 57:
            digit = char - 48
        elif 65 <= char <= 90:
            digit = char - 65 + 10
        elif 97 <= char <= 122:
            digit = char - 97 + 10
        else:
            raise Raised("NumberFormatException", node)
        total = total * radix + digit
        if digit >= radix or total > maximum:
            raise Raised("NumberFormatException", node)
    return -total if negative else total


class JavaExceptions:
    def thrown(self, frame, throw_stmt):
        _need(throw_stmt.type == "throw_statement")
        expr = _one(throw_stmt)
        for _ in range(16):
            if expr.type != "parenthesized_expression":
                break
            expr = _one(expr)
        else:
            raise Exhausted("Java throw grouping limit exceeded")
        if expr.type == "null_literal":
            return Raised("NullPointerException", throw_stmt)
        if expr.type == "identifier":
            return _rethrow(frame, expr)
        _need(expr.type == "object_creation_expression")
        hint = expr.child_by_field_name("type")
        args = expr.child_by_field_name("arguments")
        _need(args is not None)
        _limit(expr.child_count <= 32 and args.child_count <= 32)
        _need(children(expr) == [hint, args])
        message = children(args)
        if message:
            _need(len(message) == 1 and message[0].type == "string_literal")
            token = message[0]
            _limit(token.end_byte - token.start_byte <= 4098)
            _need(not token.text.startswith(b'"""') and b"\\u" not in token.text)
        return Raised(_exception(self.index, frame, hint), throw_stmt)

    def handles(self, frame, catch_clause, raised):
        param, _ = _parameter(catch_clause)
        groups = [item for item in children(param) if item.type == "catch_type"]
        _need(len(groups) == 1)
        _limit(groups[0].child_count <= 32)
        hints = children(groups[0])
        _need(hints)
        _limit(len(hints) <= 8)
        names = [_exception(self.index, frame, hint) for hint in hints]
        # Every alternative must be supported, distinct and unrelated.
        for i, name in enumerate(names):
            _need(set(_ancestors(name)).isdisjoint(names[:i] + names[i + 1:]))
        return not set(names).isdisjoint(_ancestors(raised.name))

    def bind_catch(self, frame, clause, raised):
        _, name = _parameter(clause)
        frame.values[name] = raised
        self.event(frame, clause, "catch", raised.name)

    def parse_integer(self, frame, node):
        if node.type != "method_invocation":
            return NotImplemented
        method = node.child_by_field_name("name")
        base = node.child_by_field_name("object")
        if not method or method.end_byte - method.start_byte != 8 or method.text != b"parseInt" or not base:
            return NotImplemented
        if base.end_byte - base.start_byte > 64 or base.text not in {b"Integer", b"java.lang.Integer"}:
            return NotImplemented
        args = node.child_by_field_name("arguments")
        _limit(node.child_count <= 32)
        _need(args and not node.has_error and children(node) == [base, method, args])
        token = base.text.decode()
        _standard(self.index, frame, token, "Integer")
        first = token.partition(".")[0]
        _need((frame.owner.node, first) not in self.index.base._fields)
        root = base
        while root.type == "field_access":
            root = root.child_by_field_name("object")
        _need(root.type == "identifier" and frame.binding(root) is None)
        _limit(args.child_count <= 32)
        values = children(args)
        _need(len(values) in (1, 2) and values[0].type == "string_literal")
        literal = values[0]
        _limit(literal.end_byte - literal.start_byte <= 1026)
        raw = literal.text
        _need(raw.isascii() and raw[:1] == raw[-1:] == b'"' and b'"' not in raw[1:-1]
              and b"\\" not in raw and b"\x00" not in raw)
        radix = 10
        if len(values) == 2:
            option = values[1]
            _need(option.type == "decimal_integer_literal" and option.end_byte - option.start_byte <= 2
                  and option.text.isdigit() and not option.text.startswith(b"0"))
            radix = int(option.text)
            _need(2 <= radix <= 36)
        return _parse(raw[1:-1], radix, node)
