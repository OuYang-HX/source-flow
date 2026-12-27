"""Straight-line and conditional Python string bindings with explicit imports."""
from __future__ import annotations

from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass

from tree_sitter import Node

from .model import MAX_LENGTH, Value, cache_arg, children, concat, join, literal, step, text, traced, unknown
from .python_links import Links, name as _name

Env = dict[str, Value]
_MISSING = unknown("unknown Python binding")
_MAX_TABLE_ENTRIES = 32
_SCOPES = {"lambda", "class_definition", "list_comprehension", "set_comprehension",
           "dictionary_comprehension", "generator_expression"}


def _has(node: Node, kinds: set[str]) -> bool:
    stack = [node]
    while stack:
        n = stack.pop()
        if n.type in kinds:
            return True
        stack.extend(children(n))
    return False


def _source_segment(raw: bytes) -> str:
    # Physical line breaks in source are normalized even in raw literals.
    return raw.decode().replace("\r\n", "\n").replace("\r", "\n")


def _content(node: Node, raw_string: bool) -> Value:
    # Decode only grammar-recognized escapes. Decoding an entire UTF-8 string
    # with unicode_escape would corrupt non-ASCII characters and raw strings.
    raw = node.text
    if len(raw) > 32 * MAX_LENGTH:
        return unknown("Python literal size limit exceeded")
    parts = []
    last = 0
    for piece in children(node):
        offset = piece.start_byte - node.start_byte
        plain = raw[last:offset]
        if not raw_string and b"\\" in plain:
            return unknown("unrecognized Python escape")
        parts.append(_source_segment(plain))
        if piece.type == "escape_interpolation":
            parts.append(text(piece)[0])
        elif piece.type == "escape_sequence" and piece.text.isascii():
            try:
                decoded = piece.text.replace(b"\r\n", b"\n").decode("unicode_escape")
                decoded.encode("utf-8")
            except UnicodeError:
                return unknown("unsupported Python escape")
            parts.append(decoded)
        else:
            return unknown("unsupported Python string fragment")
        last = piece.end_byte - node.start_byte
    if not raw_string and b"\\" in raw[last:]:
        return unknown("unrecognized Python escape")
    parts.append(_source_segment(raw[last:]))
    return literal("".join(parts))


@dataclass(frozen=True)
class _Context:
    index: Links
    file: str
    scope: Node

    def read(self, node: Node, env: Env, args: tuple[Value, ...] | None = None) -> Value:
        target = self.index.lookup(self.file, self.scope, node, env)
        if not target:
            return _MISSING
        file, decl = target
        key = (file, decl, args)
        cached = (file, decl, tuple(map(cache_arg, args))) if args else None
        return self.index.memo.resolve(key, lambda: self.expand(file, decl, args), cache_key=cached)

    def expand(self, file: str, decl: Node, args: tuple[Value, ...] | None) -> Value:
        field = decl.child_by_field_name
        if args is None:
            if decl.type != "assignment":
                return _MISSING
            expr = field("right")
            scope = self.index.files[file]
            bindings = {}
        else:
            if (decl.type != "function_definition" or field("type_parameters")
                    or any(c.type == "async" for c in decl.children)):
                return unknown("expected a plain Python function")
            params = children(field("parameters"))
            scope = field("body")
            body = children(scope)
            if (len(params) != len(args) or len(body) != 1 or body[0].type != "return_statement"
                    or len(children(body[0])) != 1):
                return unknown("expected a single-return Python wrapper of matching arity")
            bindings = {}
            for param, arg in zip(params, args):
                if param.type == "typed_parameter":
                    param = children(param)[0]
                if param.type != "identifier":
                    return unknown("expected simple Python positional parameters")
                bindings[_name(param)] = arg
            expr = children(body[0])[0]
        if _has(expr, {"named_expression", "yield", "await"}):
            return unknown("unsupported Python definition effects")
        value = _value(expr, bindings, _Context(self.index, file, scope))
        return step("field", decl, value) if args is None else step("return", expr.parent, value)


def _adjacent_table(node: Node, name: Node, scope: Node) -> Node | None:
    """Accept a fresh local dict only when no intervening operation can observe it."""
    if scope.type != "block":
        return None
    stmt = node.parent
    if stmt.type == "assignment" and stmt.child_by_field_name("right") == node:
        if stmt.child_by_field_name("left").type != "identifier":
            return None
        stmt = stmt.parent
    elif stmt.type == "argument_list" and stmt.named_child_count == 1:
        call = stmt.parent
        if call.type != "call" or call.child_by_field_name("function").type != "identifier":
            return None
        stmt = call.parent
    if (stmt is None or stmt.parent != scope or stmt.named_child_count != 1
            or stmt.type not in {"expression_statement", "return_statement"}):
        return None
    prior = stmt.prev_named_sibling
    while prior is not None and prior.type == "comment":
        prior = prior.prev_named_sibling
    if prior is None or prior.type != "expression_statement" or prior.named_child_count != 1:
        return None
    assignment = prior.named_child(0)
    if assignment.type != "assignment":
        return None
    left = assignment.child_by_field_name("left")
    if left.type != "identifier" or _name(left) != _name(name):
        return None
    return assignment.child_by_field_name("right")


def _plain_string(node: Node) -> bool:
    return node.type == "string" and text(node.named_child(0)).lower().rstrip("\"'") in {"", "r", "u"}


def _lookup(node: Node, env: Env, context: _Context, depth: int) -> Value:
    # A trailing comma makes even a single subscript a tuple in Python.
    if node.child_count != 4:
        return unknown("expected a single Python string key")
    table = node.child_by_field_name("value")
    if table.type == "identifier":
        table = _adjacent_table(node, table, context.scope)
    if table is None or table.type != "dictionary":
        return unknown("expected a fresh Python dictionary")
    if table.named_child_count > _MAX_TABLE_ENTRIES or table.end_byte - table.start_byte > 32 * MAX_LENGTH:
        return unknown("Python dictionary limit exceeded")
    key = node.child_by_field_name("subscript")
    if not (_plain_string(key) or (key.type == "identifier" and _name(key) in env)):
        return unknown("unsupported Python dictionary key")
    index = _value(key, env, context, depth + 1)
    if index.kind != "constant":
        return unknown("expected a constant Python dictionary key")
    seen = set()
    match = None
    # Validate every entry, even after a hit. Later duplicates or unpacking
    # could replace it. Never store a mutable container in the string env.
    for pair in children(table):
        if pair.type != "pair":
            return unknown("unsupported Python dictionary unpacking")
        item = pair.child_by_field_name("key")
        value = pair.child_by_field_name("value")
        if not _plain_string(item) or not _plain_string(value):
            return unknown("expected literal Python dictionary entries")
        label = _value(item, env, context, depth + 1)
        result = _value(value, env, context, depth + 1)
        if label.reason or result.reason or label.values[0] in seen:
            return unknown("invalid or repeated Python dictionary entry")
        seen.add(label.values[0])
        if label.values == index.values:
            match = step("field", pair, result, label, index)
    return match if match is not None else unknown("missing Python dictionary key")


@traced(0)
def _value(node: Node, env: Env, context: _Context, depth: int = 0) -> Value:
    if depth >= 48:
        return unknown("Python expression depth limit exceeded")

    def sub(n: Node):
        return _value(n, env, context, depth + 1)

    kind = node.type
    field = node.child_by_field_name
    if kind == "identifier":
        parent = node.parent
        if parent is not None and parent.type in {"attribute", "keyword_argument"}:
            if parent.child_by_field_name("attribute") == node or parent.child_by_field_name("name") == node:
                return unknown("attribute or argument name")
        if _name(node) in env:
            return env[_name(node)]
        return context.read(node, env)
    if kind == "attribute":
        return context.read(node, env)
    if kind == "subscript":
        return _lookup(node, env, context, depth)
    if kind == "call":
        arguments = field("arguments")
        if arguments.type != "argument_list":
            return unknown("expected Python positional arguments")
        args = []
        for item in children(arguments):
            value = sub(item)
            if value.reason:
                return value
            args.append(value)
        return context.read(field("function"), env, tuple(args))
    if kind == "parenthesized_expression":
        return sub(children(node)[0])
    if kind == "binary_operator" and text(field("operator")) == "+":
        left = sub(field("left"))
        return left if left.reason else concat(left, sub(field("right")))
    if kind == "conditional_expression":
        yes, test, no = children(node)
        if test.type in ("true", "false"):
            return sub(yes if test.type == "true" else no)
        return join(sub(yes), sub(no))
    if kind in {"string", "concatenated_string"}:
        parts = children(node)
        prefix = ""
        if kind == "string":
            prefix = text(parts[0]).lower().rstrip("\"'")
            if prefix not in {"", "r", "u", "f", "rf", "fr"}:
                return unknown("unsupported Python string prefix")
            parts = parts[1:-1]
        result = literal("")
        for p in parts:
            if p.type == "string_content":
                v = _content(p, "r" in prefix)
                if "f" in prefix:
                    v = step("literal", p, v)
            elif p.type == "interpolation":
                # Debug '=', conversions and format specifications are not
                # ordinary string interpolation, even on an empty format.
                expr = p.child_by_field_name("expression")
                if len(p.children) != 3 or not expr:
                    return unknown("unsupported Python f-string formatting")
                v = sub(expr)
            elif p.type == "string":
                v = sub(p)
            else:
                return unknown("unsupported Python string component")
            result = concat(result, v)
            if result.reason:
                break
        return result
    return unknown("unsupported Python expression: " + kind)


class _Flow:
    def __init__(self, targets: list[Node], values: dict[Node, Value], context: _Context):
        self.targets = sorted(set(targets), key=lambda t: t.start_byte)
        self.starts = [n.start_byte for n in self.targets]
        self.values = values
        self.context = context

    def observe(self, node: Node, env: Env, *, bind=False) -> Value | None:
        if _has(node, {"named_expression", "yield", "await"}):
            env.clear()
            return unknown("unsupported Python expression effects")
        begin = bisect_left(self.starts, node.start_byte)
        end = bisect_left(self.starts, node.end_byte, begin)
        for target in self.targets[begin:end]:
            if target.end_byte <= node.end_byte:
                self.values[target] = _value(target, env, self.context)
        if bind:
            return self.values.get(node) or _value(node, env, self.context)
        return None

    def assign(self, node: Node, env: Env) -> None:
        names = []
        expr = node
        while expr.type in {"assignment", "augmented_assignment"}:
            lhs = expr.child_by_field_name("left")
            if lhs.type != "identifier":
                env.clear()
                return
            names.append(_name(lhs))
            expr = expr.child_by_field_name("right")
            if expr is None:
                env[names[-1]] = _MISSING
                return
        value = self.observe(expr, env, bind=True)
        if node.type == "augmented_assignment":
            if text(node.child_by_field_name("operator")) != "+=":
                value = _MISSING
            else:
                value = concat(env.get(names[0], _MISSING), value)
        value = step("assign", node, value)
        for name in names:
            env[name] = value

    def branch(self, node: Node, env: Env) -> bool:
        paths = []
        for clause in [node, *node.children_by_field_name("alternative")]:
            condition = clause.child_by_field_name("condition")
            if condition is not None:
                self.observe(condition, env)
                if condition.type == "false":
                    continue
            path = env.copy()
            body = clause.child_by_field_name("consequence") or clause.child_by_field_name("body")
            if self.block(body, path):
                paths.append(path)
            if condition is None or condition.type == "true":
                break
        else:
            paths.append(env.copy())
        if not paths:
            return False
        env.clear()
        env.update(paths[0])
        for path in paths[1:]:
            # Each elif adds a new alternative to the accumulated paths.
            choice = object()
            for name in list(env):
                if name not in path:
                    del env[name]
                elif env[name] is not path[name]:
                    env[name] = join(env[name], path[name], choice)
        return True

    def block(self, block: Node, env: Env) -> bool:
        for stmt in children(block):
            if stmt.start_byte > self.starts[-1]:
                break
            if stmt.type == "if_statement":
                if not self.branch(stmt, env):
                    return False
            elif stmt.type in {"return_statement", "raise_statement"}:
                self.observe(stmt, env)
                return False
            elif stmt.type == "expression_statement" and len(children(stmt)) == 1:
                expr = children(stmt)[0]
                if expr.type in {"assignment", "augmented_assignment"}:
                    self.assign(expr, env)
                else:
                    self.observe(expr, env)
            elif stmt.type in {"import_statement", "import_from_statement", "function_definition"}:
                if _has(stmt, {"wildcard_import", "named_expression"}):
                    env.clear()
                else:
                    # A new import or function shadows its own name. Other
                    # known strings in this scope remain available as inputs.
                    for key in self.context.index.introduced(self.context.file, stmt):
                        env.pop(key, None)
            elif stmt.type != "pass_statement":
                # Loops, deletion, destructuring and unknown binding
                # forms can make prior values stale. Resume after a new write.
                env.clear()
        return True


def _scope(node: Node) -> Node | None:
    while node.parent is not None:
        parent = node.parent
        if parent.type == "function_definition":
            return node if node == parent.child_by_field_name("body") else None
        if parent.type in _SCOPES:
            return None
        node = parent
    return node if node.type == "module" else None


class Index(Links):
    def evaluate(self, file: str, targets: list[Node]) -> dict[Node, Value]:
        by_scope = defaultdict(list)
        results = dict.fromkeys(targets, unknown("unsupported Python scope or control flow"))
        for node in targets:
            scope = _scope(node)
            if scope is not None:
                by_scope[scope].append(node)
        for scope, group in by_scope.items():
            if _has(scope, {"global_statement", "nonlocal_statement"}):
                continue
            _Flow(group, results, _Context(self, file, scope)).block(scope, {})
        return results


def evaluate(root: Node, targets: list[Node], language: str) -> dict[Node, Value]:
    return Index({"main.py": root}, {"main.py": language}).evaluate("main.py", targets)
