"""Independent bounded interpreter for the Boolean teaching subset."""

import ast

from tree_sitter import Parser

from jstring.languages import grammar


class _Unknown(Exception):
    pass


def _require(condition):
    if not condition:
        raise _Unknown


def _python(source):
    # AST columns already count UTF-8 bytes.
    offsets = [0]
    for line in source.encode().split(b"\n"):
        offsets.append(offsets[-1] + len(line) + 1)
    _require("\r" not in source.replace("\r\n", ""))
    for fn in ast.parse(source).body:
        _require(isinstance(fn, ast.FunctionDef) and not fn.decorator_list)
        a = fn.args
        _require(fn.returns is None or
                 isinstance(fn.returns, ast.Constant) and fn.returns.value is None)
        _require(not (a.defaults or a.kwonlyargs or a.vararg or a.kwarg
                      or getattr(fn, "type_params", None)))
        params = a.posonlyargs + a.args
        _require(all(p.annotation is None or
                     isinstance(p.annotation, ast.Name) and p.annotation.id == "bool"
                     for p in params))
        span = (offsets[fn.lineno - 1] + fn.col_offset,
                offsets[fn.end_lineno - 1] + fn.end_col_offset)
        yield span, fn.name, [p.arg for p in params], fn.body


def _children(node):
    return [n for n in node.named_children if not n.is_extra]


def _field(node, name):
    child = node.child_by_field_name(name)
    _require(child is not None)
    return child


def _identifier(node):
    _require(node.type == "identifier")
    return node.text.decode()


def _java(source):
    _require("\\u" not in source)
    root = Parser(grammar("java")).parse(source.encode()).root_node
    _require(not root.has_error)
    cls, = _children(root)
    _require(cls.type == "class_declaration")
    _require(all(n.type in {"modifiers", "identifier", "class_body"} for n in _children(cls)))
    for fn in _children(_field(cls, "body")):
        _require(fn.type == "method_declaration" and _field(fn, "type").type == "void_type")
        mods, = [n for n in _children(fn) if n.type == "modifiers"]
        flags = {n.type for n in mods.children if not n.is_extra}
        _require("static" in flags and flags <= {"static", "public", "private", "protected", "final"})
        params = []
        for p in _children(_field(fn, "parameters")):
            _require(p.type == "formal_parameter" and _field(p, "type").text == b"boolean"
                     and not p.child_by_field_name("dimensions"))
            params.append(_identifier(_field(p, "name")))
        yield ((fn.start_byte, fn.end_byte), _identifier(_field(fn, "name")),
               params, [_field(fn, "body")])


class _Run:
    def __init__(self, functions, targets):
        self.functions = functions
        self.targets = targets
        self.active = set()
        self.hit = set()
        self.remaining = 20_000

    def tick(self):
        self.remaining -= 1
        _require(self.remaining >= 0)

    def call(self, name, values):
        self.tick()
        params, body = self.functions[name]
        _require(len(values) == len(params))
        if name in self.targets:
            self.hit.add(name)
            return
        key = name, values
        _require(key not in self.active and len(self.active) < 64)
        self.active.add(key)
        self.block(body, dict(zip(params, values)))
        self.active.remove(key)

    def value(self, node, env):
        self.tick()
        if isinstance(node, ast.AST):
            if isinstance(node, ast.Name):
                return env[node.id]
            if isinstance(node, ast.Constant) and type(node.value) is bool:
                return node.value
            if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
                return not self.value(node.operand, env)
            if isinstance(node, ast.BoolOp):
                combine = all if isinstance(node.op, ast.And) else any
                return combine(self.value(n, env) for n in node.values)
            raise _Unknown
        if node.type == "identifier":
            return env[_identifier(node)]
        if node.type in ("true", "false"):
            return node.type == "true"
        if node.type == "parenthesized_expression":
            inner, = _children(node)
            return self.value(inner, env)
        if node.type == "unary_expression" and _field(node, "operator").type == "!":
            return not self.value(_field(node, "operand"), env)
        if node.type == "binary_expression":
            op = _field(node, "operator").type
            left = self.value(_field(node, "left"), env)
            if op == "&&":
                return left and self.value(_field(node, "right"), env)
            if op == "||":
                return left or self.value(_field(node, "right"), env)
        raise _Unknown

    def block(self, statements, env):
        """True propagates a bare return through enclosing blocks."""
        for stmt in statements:
            self.tick()
            if isinstance(stmt, ast.AST):
                if isinstance(stmt, ast.Pass):
                    continue
                if isinstance(stmt, ast.Return) and stmt.value is None:
                    return True
                if isinstance(stmt, ast.If):
                    branch = stmt.body if self.value(stmt.test, env) else stmt.orelse
                    if self.block(branch, env):
                        return True
                    continue
                _require(isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call))
                call = stmt.value
                _require(isinstance(call.func, ast.Name) and not call.keywords)
                name, args = call.func.id, call.args
                _require(name not in env)
            else:
                if stmt.type == "block":
                    if self.block(_children(stmt), env):
                        return True
                    continue
                if stmt.type == "return_statement" and not _children(stmt):
                    return True
                if stmt.type == "if_statement":
                    taken = self.value(_field(stmt, "condition"), env)
                    branch = stmt.child_by_field_name("consequence" if taken else "alternative")
                    if branch is not None and self.block([branch], env):
                        return True
                    continue
                _require(stmt.type == "expression_statement")
                call, = _children(stmt)
                _require(call.type == "method_invocation" and not call.child_by_field_name("object")
                         and not call.child_by_field_name("type_arguments"))
                name = _identifier(_field(call, "name"))
                args = _children(_field(call, "arguments"))
            _require(len(args) <= 4)
            self.call(name, tuple(self.value(n, env) for n in args))
        return False


def rows(c):
    """Return reachable input indices per component, or None for an incomplete audit."""
    try:
        source, width = c["source"], c["inputs"]
        _require(type(width) is int and 1 <= width <= 4)
        _require(isinstance(source, str) and len(source.encode()) <= 65_536)
        parse = {"java": _java, "python": _python}[c["language"]]
        spans, functions = {}, {}
        for span, name, params, body in parse(source):
            _require(name not in functions and len(set(params)) == len(params) <= 4)
            spans[span] = name
            functions[name] = params, body
        entry = spans[tuple(c["entry"])]
        targets = [spans[tuple(s)] for s in c["components"]]
        _require(entry not in targets and len(functions[entry][0]) == width)
        if c["language"] == "python":
            # Even unreachable bindings change Python name resolution for the entire function.
            for name, (_, body) in functions.items():
                if name not in targets:
                    for stmt in body:
                        for n in ast.walk(stmt):
                            _require(not isinstance(n, (ast.Store, ast.Del, ast.Import, ast.ImportFrom,
                                                       ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef,
                                                       ast.Yield, ast.YieldFrom, ast.ExceptHandler, ast.Match)))
        result = [[] for _ in targets]
        for index in range(1 << width):
            run = _Run(functions, set(targets))
            run.call(entry, tuple(bool(index & (1 << bit)) for bit in range(width)))
            for name, reached in zip(targets, result):
                if name in run.hit:
                    reached.append(index)
        return result
    except (_Unknown, LookupError, TypeError, ValueError, SyntaxError, RecursionError, OverflowError):
        return None
