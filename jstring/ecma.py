"""Local string propagation for the ECMAScript family of syntax trees.

A nested function inherits only known const bindings. No JavaScript is run.
"""
from __future__ import annotations

from bisect import bisect_left
from tree_sitter import Node

from .decision_errors import require_individual
from .ecma_links import WRITES, Modules, Reference, signature
from .model import MAX_LENGTH, Value, cache_arg, children, concat, join, literal, step, text, traced, unknown
from .snapshot import Memo

_FUNCTIONS = {
    "function_declaration", "function_expression", "generator_function",
    "generator_function_declaration", "method_definition", "arrow_function",
}
_DECLS = {"lexical_declaration", "variable_declaration"}
_ABSENT = unknown("unresolved or mutable binding")
_ESCAPES = {
    "\\": "\\", "'": "'", '"': '"', "`": "`", "$": "$", "/": "/",
    "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t", "v": "\v", "0": "\0",
    "\n": "", "\r": "", "\r\n": "", "\u2028": "", "\u2029": "",
}


def _name(n: Node) -> str:
    # JS distinguishes format characters in names, unlike Java.
    return n.text.decode()


def _identifiers(n: Node | None) -> set[str]:
    """Overapproximate names bound by a pattern or affected by a write."""
    stack = [n] if n is not None else []
    names = set()
    while stack:
        part = stack.pop()
        if part.type in {"identifier", "shorthand_property_identifier_pattern", "type_identifier"}:
            names.add(_name(part))
        else:
            stack.extend(children(part))
    return names


def _write_names(n: Node) -> set[str]:
    if n.type in WRITES:
        return _identifiers(n.child_by_field_name("left") or n.child_by_field_name("argument"))
    if n.type == "variable_declarator":
        return _identifiers(n.child_by_field_name("name"))
    return set()


def _escape(raw: str) -> Value:
    code = raw[1:]
    if code in _ESCAPES:
        return literal(_ESCAPES[code])
    if code.startswith(("u", "x")):
        digits = code[1:]
        if digits.startswith("{") and digits.endswith("}"):
            digits = digits[1:-1]
        try:
            point = int(digits, 16)
            if not 0xD800 <= point <= 0xDFFF:
                return literal(chr(point))
        except (ValueError, OverflowError):
            pass
    return unknown("unsupported string escape")


class _Local:
    """A simple nested wrapper closes over currently known constants only."""

    def __init__(self, fn: Node, env: _ENV, constants: set[str], memo: Memo):
        self.sig = signature(fn)
        self.scope = {k: env[k] for k in constants if k in env}
        if fn.type != "arrow_function":
            self.scope.pop("arguments", None)
        self.memo = memo

    def read(self, args: tuple[Value, ...] | None = None) -> Value:
        if self.sig is None or args is None or len(args) != len(self.sig[0]):
            return unknown("expected a simple local wrapper call")
        params, body = self.sig

        def compute():
            value = _value(body, {**self.scope, **dict(zip(params, args, strict=True))})
            return step("return", body, value)

        key = (self, tuple(map(cache_arg, args)))
        return self.memo.resolve((self, args), compute, cache_key=key)


class _Table(dict[str, Value]):
    """Own string fields of a const initialized by Object.freeze({...})."""

    __slots__ = ()


_ENV = dict[str, Value | Reference | _Local | _Table]


def _freeze_call(n: Node | None) -> bool:
    if n is None or n.type != "call_expression":
        return False
    fn = n.child_by_field_name("function")
    return bool(fn and fn.type == "member_expression" and fn.end_byte - fn.start_byte == len(b"Object.freeze")
                and fn.text == b"Object.freeze"
                and not n.child_by_field_name("optional_chain")
                and not n.child_by_field_name("type_arguments"))


def _frozen_table(call: Node, env: _ENV) -> _Table | None:
    args = call.child_by_field_name("arguments")
    if not args or args.type != "arguments" or args.named_child_count != 1:
        return None
    obj = args.named_child(0)
    if obj.type != "object" or obj.named_child_count > 32 or obj.end_byte - obj.start_byte > 32 * MAX_LENGTH:
        return None
    fields = _Table()
    for pair in children(obj):
        if pair.type != "pair":
            return None
        key = pair.child_by_field_name("key")
        expr = pair.child_by_field_name("value")
        if key.type == "property_identifier" and b"\\" not in key.text:
            name = _name(key)
        elif key.type == "string" and (quoted := _value(key, env)).kind == "constant":
            name = quoted.values[0]
        else:
            return None
        if name in fields or name in {"__proto__", "constructor", "prototype"}:
            return None
        if expr.type != "string" and not (expr.type == "identifier" and isinstance(env.get(_name(expr)), Value)):
            return None
        item = _value(expr, env)
        if item.kind != "constant":
            return None
        fields[name] = step("field", pair, item)
    return fields


def _lookup(n: Node, env: _ENV) -> Reference | Value | _Local:
    if n.type == "identifier":
        ref = env.get(_name(n), _ABSENT)
        return _ABSENT if isinstance(ref, _Table) else ref
    if n.type == "member_expression" and not n.child_by_field_name("optional_chain"):
        receiver = n.child_by_field_name("object")
        key = n.child_by_field_name("property")
        if receiver.type == "identifier" and key.type == "property_identifier":
            ref = env.get(_name(receiver))
            if isinstance(ref, Reference):
                return ref.member(_name(key)) or _ABSENT
            if isinstance(ref, _Table):
                return ref.get(_name(key), _ABSENT)
    return _ABSENT


@traced(0)
def _value(n: Node, env: _ENV, depth: int = 0) -> Value:
    if depth >= 48:
        return unknown("expression depth limit exceeded")
    kind = n.type
    get = n.child_by_field_name

    def sub(child: Node) -> Value:
        return _value(child, env, depth + 1)

    if kind in {"identifier", "member_expression"}:
        ref = _lookup(n, env)
        return ref if isinstance(ref, Value) else ref.read()
    if kind == "subscript_expression" and not get("optional_chain"):
        receiver = get("object")
        if receiver.type == "identifier" and isinstance(table := env.get(_name(receiver)), _Table):
            key = sub(get("index"))
            if key.kind == "constant":
                return step("read", n, table.get(key.values[0], _ABSENT), key)
        return _ABSENT
    if kind == "call_expression":
        ref = _lookup(get("function"), env)
        args = get("arguments")
        if (isinstance(ref, Value) or not args or args.type != "arguments"
                or get("optional_chain") or get("type_arguments")):
            return unknown("unsupported function call")
        actuals = []
        for arg in children(args):
            value = sub(arg)
            if value.reason:
                return value
            actuals.append(value)
        return ref.read(tuple(actuals))
    if kind in {"string", "template_string"}:
        if n.parent and (n.parent.type == "jsx_attribute" or
                         (kind == "template_string" and n.parent.type == "call_expression"
                          and n.parent.child_by_field_name("arguments") == n)):
            return unknown("attribute or tagged template")
        result = literal("")
        for part in children(n):
            if part.type == "string_fragment":
                s = text(part)
                if kind == "template_string":
                    s = s.replace("\r\n", "\n").replace("\r", "\n")
                item = literal(s)
            elif part.type == "escape_sequence":
                item = _escape(text(part))
            elif part.type == "template_substitution" and len(children(part)) == 1:
                item = sub(children(part)[0])
            else:
                return unknown("unsupported string component")
            if kind == "template_string" and part.type != "template_substitution":
                item = step("literal", part, item)
            result = concat(result, item)
            if result.reason:
                break
        return result
    if kind in {"parenthesized_expression", "as_expression", "non_null_expression",
                "satisfies_expression", "jsx_expression", "type_assertion"}:
        parts = children(n)
        if parts:
            return sub(parts[-1] if kind == "type_assertion" else parts[0])
    if kind == "binary_expression" and get("operator") and get("operator").type == "+":
        return concat(sub(get("left")), sub(get("right")))
    if kind == "ternary_expression":
        test = get("condition")
        pending = [test]
        while pending:
            part = pending.pop()
            if part.type in WRITES or part.type in {"call_expression", "new_expression", "await_expression"}:
                return unknown("unsupported condition effects")
            pending.extend(children(part))
        condition = test.type
        if condition in {"true", "false"}:
            return sub(get("consequence" if condition == "true" else "alternative"))
        return join(sub(get("consequence")), sub(get("alternative")))
    return unknown(f"unsupported expression: {kind}")


def _declaration(n: Node) -> Node:
    return (n.child_by_field_name("declaration") or n) if n.type == "export_statement" else n


def _declarators(node: Node):
    for decl in children(node):
        if decl.type == "variable_declarator":
            yield decl.child_by_field_name("name"), decl.child_by_field_name("value")


class _Flow:
    def __init__(self, root: Node, targets: list[Node], results: dict[Node, Value],
                 functions: dict[Node, Reference] | None = None, *, native_freeze: bool = True):
        self.targets = sorted(targets, key=lambda x: x.start_byte)
        self.starts = [x.start_byte for x in self.targets]
        self.results = results
        self.functions = functions or {}
        self.module = functions is not None
        self.memo = Memo()
        self.captured_writes = set()
        self.reassigned = set()
        declared = set()
        self.hoisted = set()
        self.dynamic = False
        self.native_freeze = native_freeze
        # A local may be changed by a callback, even before its declaration in
        # the source text. Do not propagate those mutable names in this frame.
        stack = [(root, False)]
        while stack:
            n, nested = stack.pop()
            kind = n.type
            if kind in {"identifier", "type_identifier", "shorthand_property_identifier_pattern"}:
                raw = n.text
                if b"\\" in raw:
                    self.dynamic = True  # escaped bindings could shadow other names
                # Conservatively reject Object declarations, imports, aliases
                # and any use except as the receiver of Object.freeze(...).
                if raw == b"Object":
                    member = n.parent
                    if member.type != "member_expression" or not _freeze_call(member.parent):
                        self.native_freeze = False
                elif raw in {b"globalThis", b"window", b"global", b"self", b"Reflect"}:
                    self.native_freeze = False
            elif kind == "shorthand_property_identifier" and n.text == b"Object":
                self.native_freeze = False
            elif kind == "this" and (n.parent.type != "member_expression"
                                       or n.parent.child_by_field_name("property").text == b"Object"):
                self.native_freeze = False
            if kind == "call_expression" and (fn := n.child_by_field_name("function")):
                if fn.type == "identifier" and _name(fn) == "eval":
                    self.dynamic = True
            if kind in WRITES:
                names = _write_names(n)
                self.reassigned.update(names)
                if nested:
                    self.captured_writes.update(names)
            elif kind == "unary_expression" and n.child(0).type == "delete":
                self.reassigned.update(_identifiers(n.child_by_field_name("argument")))
            elif kind in {"function_declaration", "function_signature"}:
                names = _identifiers(n.child_by_field_name("name"))
                self.reassigned.update(declared & names)
                declared.update(names)
            elif not nested and n.type == "variable_declaration":
                for name, _ in _declarators(n):
                    self.hoisted.update(_identifiers(name))
            if n.named_child_count:
                stack.extend((c, nested or c.type in _FUNCTIONS) for c in children(n))

    def within(self, n: Node) -> list[Node]:
        first = bisect_left(self.starts, n.start_byte)
        last = bisect_left(self.starts, n.end_byte, first)
        return [x for x in self.targets[first:last] if x.end_byte <= n.end_byte]

    def run(self, body: Node, env: _ENV, constants: set[str]) -> None:
        if self.dynamic:
            return
        for name in self.hoisted:
            env[name] = _ABSENT
            constants.discard(name)
        if body.type in {"program", "statement_block"}:
            self.block(body, env, constants)
        else:
            self.expression(body, env, constants)

    def function(self, n: Node, env: _ENV, constants: set[str]) -> None:
        body = n.child_by_field_name("body")
        if not body or not (targets := self.within(body)):
            return
        params = n.child_by_field_name("parameters") or n.child_by_field_name("parameter")
        hidden = _identifiers(params)
        hidden.update(_identifiers(n.child_by_field_name("name")))
        if n.type != "arrow_function":
            hidden.add("arguments")
        inherited = {k: env[k] for k in constants - hidden if k in env}
        fixed = set(inherited)
        if params:
            for param in children(params) if params.type == "formal_parameters" else [params]:
                binding = param.child_by_field_name("pattern") or param
                if binding.type == "identifier":
                    inherited[_name(binding)] = unknown("parameter: " + _name(binding))
        _Flow(body, targets, self.results, native_freeze=self.native_freeze).run(body, inherited, fixed)

    def expression(self, n: Node, env: _ENV, constants: set[str], *, bind: bool = False) -> Value | None:
        """Expressions containing writes lose precision, including sibling reads."""
        pending = [n]
        writes = set()
        closures = []
        classes = []
        while pending:
            part = pending.pop()
            if part.type in {"class", "class_declaration", "struct_declaration"}:
                classes.append(part)
            if part.type in _FUNCTIONS:
                closures.append(part)
                continue
            writes.update(_write_names(part))
            pending.extend(children(part))
        if writes:
            for name in writes & env.keys():
                env[name] = unknown("unsupported write")
            return unknown("expression with side effects")
        # A named class expression can hide an outer binding. Field
        # initializers can run after subsequent mutations at construction.
        for fn in closures:
            hidden = set()
            for cls in classes:
                if cls.start_byte <= fn.start_byte < cls.end_byte:
                    hidden.update(_identifiers(cls.child_by_field_name("name")))
            self.function(fn, env, constants - hidden)
        scopes = closures + classes
        for target in self.within(n):
            if not any(scope.start_byte <= target.start_byte < scope.end_byte for scope in scopes):
                self.results[target] = _value(target, env)
        if bind:
            return self.results.get(n) or _value(n, env)
        return None

    def assign(self, name: str, value: Value, env: _ENV, constants: set[str]) -> None:
        if name in env:
            env[name] = _ABSENT if name in self.captured_writes or name in constants else value

    def block(self, node: Node, env: _ENV, constants: set[str]) -> bool:
        statements = [_declaration(s) for s in children(node)]
        # Predeclare lexical bindings. A later declaration shadows an outer
        # name throughout this block, including its own initializer.
        local = set()
        for stmt in statements:
            if stmt.type == "lexical_declaration":
                for name, _ in _declarators(stmt):
                    local.update(_identifiers(name))
            elif stmt.type in _FUNCTIONS | {"class_declaration", "struct_declaration"}:
                local.update(_identifiers(stmt.child_by_field_name("name")))
        saved = {k: env[k] for k in local if k in env}
        constants = constants - local
        for name in local:
            env[name] = _ABSENT
        for stmt in statements:
            if stmt.type == "function_declaration" and stmt in self.functions:
                name = _name(stmt.child_by_field_name("name"))
                env[name] = self.functions[stmt]
                constants.add(name)
        reachable = True
        for stmt in statements:
            if not reachable:
                break
            reachable = self.statement(stmt, env, constants)
        for name in local:
            env.pop(name, None)
        env.update(saved)
        return reachable

    def statement(self, node: Node, env: _ENV, constants: set[str]) -> bool:
        kind = node.type
        get = node.child_by_field_name
        if kind == "statement_block":
            return self.block(node, env, constants)
        if kind in _DECLS:
            const = bool(get("kind") and get("kind").type == "const")
            for name, initializer in _declarators(node):
                if initializer is None:
                    continue
                value = self.expression(initializer, env, constants, bind=True)
                if name.type != "identifier":
                    for key in _identifiers(name) & env.keys():
                        env[key] = _ABSENT
                elif const:
                    if not self.module and initializer.type in {"arrow_function", "function_expression"}:
                        value = _Local(initializer, env, constants, self.memo)
                    elif (self.native_freeze and _freeze_call(initializer)
                          and _name(name) not in self.reassigned and "Object" not in env):
                        value = _frozen_table(initializer, env) or _ABSENT
                    else:
                        value = step("declare", name.parent, value)
                    env[_name(name)] = self.functions.get(initializer, value)
                    constants.add(_name(name))
                else:
                    self.assign(_name(name), step("declare", name.parent, value), env, constants)
        elif kind == "if_statement":
            cond, yes, no = get("condition"), get("consequence"), get("alternative")
            self.expression(cond, env, constants)
            if no and no.type == "else_clause":
                no = children(no)[0]
            while cond.type == "parenthesized_expression":
                cond = children(cond)[0]
            if cond.type == "true":
                return self.statement(yes, env, constants)
            if cond.type == "false":
                return not no or self.statement(no, env, constants)
            other = env.copy()
            left = self.statement(yes, other, constants)
            right = not no or self.statement(no, env, constants)
            if left and right:
                choice = object()
                for name in env:
                    a, b = other.get(name, _ABSENT), env[name]
                    # Equal results can originate from different assignments.
                    if a is b:
                        continue
                    if isinstance(a, Value) and isinstance(b, Value):
                        env[name] = join(a, b, choice)
                    elif a != b:
                        env[name] = _ABSENT
            elif left:
                env.update(other)
            return left or right
        elif kind == "expression_statement":
            expr = children(node)[0]
            lhs = expr.child_by_field_name("left")
            if (expr.type in {"assignment_expression", "augmented_assignment_expression"}
                    and lhs and lhs.type == "identifier"):
                name = _name(lhs)
                before = env.get(name, _ABSENT)
                value = self.expression(expr.child_by_field_name("right"), env, constants, bind=True)
                if expr.type == "augmented_assignment_expression":
                    op = expr.child_by_field_name("operator")
                    value = concat(before, value) if op and op.type == "+=" and isinstance(before, Value) else _ABSENT
                self.assign(name, step("assign", expr, value), env, constants)
            else:
                self.expression(expr, env, constants)
        elif kind in {"return_statement", "throw_statement"}:
            self.expression(node, env, constants)
            return False
        elif kind in _FUNCTIONS:
            self.function(node, env, constants)
            if not self.module and kind == "function_declaration":
                name = _name(get("name"))
                if name in env and name not in self.reassigned:
                    env[name] = _Local(node, env, constants, self.memo)
                    constants.add(name)
        elif kind in {"class_declaration", "struct_declaration", "export_statement"}:
            self.expression(node, env, constants)
        else:
            # Unknown control flow may mutate locals. Never reuse stale values.
            stack = [node]
            while stack:
                part = stack.pop()
                for name in _write_names(part) & env.keys():
                    env[name] = _ABSENT
                stack.extend(children(part))
        return True


class Index:
    """One immutable snapshot for explicitly supplied JS, TS, TSX and ArkTS files."""

    def __init__(self, files: dict[str, Node], languages: dict[str, str]):
        self.files = files
        self.links = Modules(files, languages, _value, _write_names)

    def evaluate(self, file: str, targets: list[Node]) -> dict[Node, Value]:
        results = dict.fromkeys(targets, unknown("unsupported or unreachable control flow"))
        mod = self.links.modules.get(file)
        if targets and mod:
            env = {name: mod.scope[name] for name in mod.imports}
            try:
                root = self.files[file]
                _Flow(root, targets, results, mod.functions).run(root, env, set(env))
            except RecursionError:
                require_individual()
                return dict.fromkeys(targets, unknown("structure nesting limit exceeded"))
        return results


def evaluate(root: Node, targets: list[Node], language: str) -> dict[Node, Value]:
    """Answer exact string-expression queries on one parsed ECMAScript file."""
    return Index({"input": root}, {"input": language}).evaluate("input", targets)
