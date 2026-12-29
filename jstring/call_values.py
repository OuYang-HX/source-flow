"""On-demand numeric application of small, directly resolved functions.

The scalar interpreter handles arithmetic and short circuiting. This pass adds
only calls, immutable local bindings and a small statement language. No source
is compiled, imported, or executed. Caches are owned by one source snapshot.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import partial
from unicodedata import normalize

from tree_sitter import Node

from .bindings import Bindings
from .direct_calls import DirectCalls, Target, Unresolved
from .engine import Evaluator
from .review_scope import _CONTAINERS
from .scalar import _Evaluation, _Unknown
from .structure import CALLS, FUNCTIONS, enclosing, position

_KINDS = {bool: "boolean", int: "integer", float: "float"}
_CALLS = {"call", "call_expression", "method_invocation"}
_BLOCKS = {"block", "statement_block", "compound_statement", "statement_list", "else_clause"}
_UNITS = {"program", "module", "translation_unit", "source_file"} | FUNCTIONS
_NESTED = FUNCTIONS | _CONTAINERS
_TYPED_JS = {"typescript", "tsx", "arkts"}
_TYPES = {
    "java": {int: b"int", bool: b"boolean", float: b"double"},
    "go": {int: b"int", bool: b"bool", float: b"float64"},
    "rust": {int: b"i32", bool: b"bool", float: b"f64"},
    "cpp": {int: b"int", bool: b"bool", float: b"double"},
    "c": {int: b"int", bool: b"_Bool", float: b"double"},
}
_DECLARATIONS = {"local_variable_declaration", "lexical_declaration", "declaration"}
_REJECT = {"yield", "yield_expression", "yield_statement", "await", "await_expression",
           "assignment_expression", "assignment_statement", "update_expression",
           "augmented_assignment", "augmented_assignment_expression", "compound_assignment_expr",
           "named_expression", "global_statement", "nonlocal_statement", "macro_invocation"}


def _one(node: Node | None) -> Node:
    children = [c for c in node.named_children if not c.is_extra] if node else []
    if len(children) != 1:
        raise _Unknown("expected a single expression")
    return children[0]


def _name(node: Node, lang: str) -> bytes:
    token = node.text
    if len(token) > 256 or b"\\" in token:
        raise _Unknown("unsupported local name")
    if lang == "rust":
        token = token.removeprefix(b"r#")
    if not token.isascii() and lang in {"python", "rust"}:
        return normalize("NFKC" if lang == "python" else "NFC", token.decode()).encode()
    return token


def _type(lang: str, node: Node, value, *, result=False, c_bool=None):
    """Only transfer scalar values without implicit conversion."""
    if lang in {"python", "javascript"}:
        return value
    if lang in _TYPED_JS:
        if node.type == "lexical_declaration":
            node = _one(node)
        hint = node.child_by_field_name("return_type" if result else "type")
        if hint:
            token = _one(hint)
            expected = b"boolean" if type(value) is bool else b"number"
            if token.type != "predefined_type" or token.text != expected:
                raise _Unknown("unmodeled scalar annotation")
        return value
    if lang == "java" and node.child_by_field_name("dimensions"):
        raise _Unknown("array signature")
    if lang in {"c", "cpp"}:
        if any(c.type == "type_qualifier" and c.text not in {b"const", b"constexpr"} for c in node.named_children):
            raise _Unknown("unsupported type qualifier")
        if result:
            decl = node.child_by_field_name("declarator")
            if not decl or decl.type != "function_declarator":
                raise _Unknown("indirect return type")
    field = {"go": "result", "rust": "return_type"}.get(lang, "type") if result else "type"
    hint = node.child_by_field_name(field)
    if hint is None and not result and lang in {"go", "rust"} and node.type in {
            "let_declaration", "short_var_declaration", "var_spec", "const_spec"}:
        return value
    if not hint or hint.end_byte - hint.start_byte > 16:
        raise _Unknown("missing scalar type")
    token = hint.text
    if lang == "c" and token == b"_Bool" and c_bool and not c_bool("_Bool"):
        raise _Unknown("uncertain C boolean type")
    if (token == _TYPES[lang][type(value)]
            or token == b"var" and lang == "java" and node.type == "local_variable_declaration"
            or token == b"auto" and lang == "cpp" and node.type == "declaration"):
        return value
    raise _Unknown("unmodeled scalar conversion")


def _declaration(stmt: Node):
    """One fresh local with a simple, explicit initializer."""
    kind = stmt.type
    if kind in _DECLARATIONS:
        decls = [c for c in stmt.named_children if c.type in {"variable_declarator", "init_declarator"}]
        if (len(decls) != 1 or len(stmt.children_by_field_name("declarator")) > 1
                or any(c.type == "storage_class_specifier" for c in stmt.named_children)):
            raise _Unknown("unsupported local declaration")
        decl = decls[0]
        name = decl.child_by_field_name("name") or decl.child_by_field_name("declarator")
        value = decl.child_by_field_name("value")
    elif kind == "assignment":  # Python
        name, value = stmt.child_by_field_name("left"), stmt.child_by_field_name("right")
    elif kind == "short_var_declaration":
        name, value = _one(stmt.child_by_field_name("left")), _one(stmt.child_by_field_name("right"))
    elif kind in {"var_spec", "const_spec"}:
        if len(stmt.children_by_field_name("name")) != 1:
            raise _Unknown("multiple declaration targets")
        name = stmt.child_by_field_name("name")
        value = stmt.child_by_field_name("value")
        if value:
            value = _one(value)
    elif kind == "let_declaration":
        name, value = stmt.child_by_field_name("pattern"), stmt.child_by_field_name("value")
    else:
        raise _Unknown("unsupported callee statement")
    if not name or name.type != "identifier" or not value:
        raise _Unknown("expected a scalar local")
    return name, value


@dataclass(frozen=True, slots=True)
class _Call:
    target: Node
    file: str
    source: str
    site: Node

    def render(self):
        return dict(position(self.target), file=self.file, site=dict(position(self.site), file=self.source))


@dataclass(frozen=True, slots=True)
class _Summary:
    value: bool | int | float
    calls: tuple[_Call, ...]
    height: int
    work: int


class _Query:
    def __init__(self, owner: CallValues):
        self.owner = owner
        self.active = set()
        self.heights = []
        self.calls: list[_Call] = []
        self.work = 4096

    def spend(self, amount=1):
        self.work -= amount
        if self.work < 0:
            raise _Unknown("call evaluation work limit exceeded")

    def invoke(self, caller: _Frame, node: Node, depth: int, *, constants=None):
        if len(self.calls) >= self.owner.max_calls:
            raise _Unknown("call count limit exceeded")
        target = self.owner.resolver.resolve(caller.file, node)
        if len(target.arguments) > 32 or len(target.arguments) != len(target.params):
            raise _Unknown("unsupported argument count")
        self.calls.append(_Call(target.unit, target.file, caller.file, node))
        if constants is None:
            args = tuple(caller.visit(n, depth + 1) for n in target.arguments)
        else:
            if len(constants) != len(target.arguments) or any(type(v) not in _KINDS for v in constants):
                raise _Unknown("expected one scalar constant per argument")
            self.spend(len(constants))
            args = tuple(caller.checked(v, depth + 1) for v in constants)
        if target.unit in self.active:
            raise _Unknown("recursive call")
        if len(self.active) >= self.owner.max_depth:
            raise _Unknown("call depth limit exceeded")
        # In Python bool, int and float compare equal for some distinct inputs.
        key = target.unit, tuple((type(v), v) for v in args)
        cached = self.owner._memo.get(key)
        # Fall back to walking if a summary cannot be replayed in full. This
        # preserves both diagnostics and the exact prefix of available evidence.
        if (cached is not None and cached.work <= self.work
                and len(self.calls) + len(cached.calls) <= self.owner.max_calls
                and len(self.active) + cached.height <= self.owner.max_depth
                and not any(event.target in self.active for event in cached.calls)):
            self.spend(cached.work)
            self.calls.extend(cached.calls)
            height, value = cached.height, cached.value
        else:
            start, work = len(self.calls), self.work
            self.active.add(target.unit)
            self.heights.append(1)
            try:
                frame = _Frame(self, target.file, target.unit, local=True)
                value = frame.run(target, args)
            finally:
                self.active.remove(target.unit)
                height = self.heights.pop()
            if len(self.owner._memo) < 1024:
                self.owner._memo[key] = _Summary(value, tuple(self.calls[start:]), height, work - self.work)
        if self.heights:
            self.heights[-1] = max(self.heights[-1], height + 1)
        return value


class _Frame(_Evaluation):
    """One caller expression or function application."""

    def __init__(self, query: _Query, file: str, unit: Node, local=False):
        ev = query.owner.evaluator
        lang = ev.language_of(file)
        super().__init__(lang, {}, c_bool=partial(ev._c_bool_context, file) if lang == "c" else None)
        self.query, self.file, self.unit = query, file, unit
        self.local = local
        self.env = {}
        self.initials = {}
        self.applied = {}

    def _read(self, node, depth):
        if self.local:
            key = _name(node, self.lang)
            if key not in self.env:
                raise _Unknown("unresolved callee binding")
            return self.env[key]
        bindings = self.query.owner._bindings(self.unit, self.lang)
        initial = bindings.initializer(node)
        if initial is None or initial.end_byte > node.start_byte:
            raise _Unknown("unknown or mutable argument")
        if initial not in self.initials:
            outer = initial.parent
            while outer and outer.type in {"expression_list", "parenthesized_expression"}:
                outer = outer.parent
            if outer and outer.type in {"variable_declarator", "init_declarator"}:
                outer = outer.parent
            if outer is None:
                raise _Unknown("missing local declaration")
            _declaration(outer)
            self.initials[initial] = _type(self.lang, outer, self.visit(initial, depth + 1), c_bool=self.c_bool)
        return self.initials[initial]

    def visit(self, node, depth):
        self.query.spend()
        if depth > 32 or node is None or node.end_byte - node.start_byte > 16_384:
            raise _Unknown("call expression limit exceeded")
        if node.type == "identifier":
            return self._read(node, depth)
        if node.type in _CALLS:
            # Unit mode can encounter a call first as a site and then again
            # as an initializer. Count the corresponding invocation only once.
            if node in self.applied:
                return self.applied[node]
            return self.query.invoke(self, node, depth)
        value = super().visit(node, depth)
        if type(value) not in _KINDS:
            raise _Unknown("expected numeric or boolean expression")
        return value

    def run(self, target: Target, args):
        self.query.owner._check_unit(self.unit, self.lang)
        for name, value in zip(target.params, args, strict=True):
            key = _name(name, self.lang)
            if key in self.env:
                raise _Unknown("ambiguous parameter")
            self.env[key] = _type(self.lang, name.parent, value, c_bool=self.c_bool)
        body = self.unit.child_by_field_name("body")
        if self.unit.type == "arrow_function" and body.type != "statement_block":
            value = self.visit(body, 0)
        else:
            value = self._statement(body, 0, tail=self.lang == "rust")
        if value is None:
            raise _Unknown("no scalar return on this path")
        return _type(self.lang, self.unit, value, result=True, c_bool=self.c_bool)

    def _statement(self, node, depth, tail=False):
        self.query.spend()
        if node is None or depth > 32:
            raise _Unknown("callee statement limit exceeded")
        kind = node.type
        if kind in _BLOCKS:
            statements = [c for c in node.named_children if not c.is_extra]
            for index, stmt in enumerate(statements):
                value = self._statement(stmt, depth + 1, tail and index == len(statements) - 1)
                if value is not None:
                    return value
            return None
        if kind in {"return_statement", "return_expression"}:
            expr = _one(node)
            return self.visit(_one(expr) if expr.type == "expression_list" else expr, 0)
        if kind in {"if_statement", "if_expression", "elif_clause"}:
            for arm in (node, *node.children_by_field_name("alternative")):
                if arm != node and arm.type != "elif_clause":
                    return self._statement(arm, depth + 1, tail)
                if arm.child_by_field_name("initializer"):
                    raise _Unknown("conditional initializer")
                test = arm.child_by_field_name("condition")
                if test and test.type == "condition_clause":
                    test = _one(test)
                if self.condition(self.visit(test, 0)):
                    return self._statement(arm.child_by_field_name("consequence"), depth + 1, tail)
            return None
        if kind in {"expression_statement", "var_declaration", "const_declaration"}:
            statement = _one(node)
            if self.lang == "rust" and statement.type in {"return_expression", "if_expression"}:
                return self._statement(statement, depth + 1, tail and node.children[-1].type != ";")
            node = statement
        elif tail:
            return self.visit(node, 0)
        # Restrict declarations to the outer block. This excludes shadowing,
        # loop-carried writes and assignments that only dominate one branch.
        if depth > (2 if self.lang == "go" else 1):
            raise _Unknown("conditional local binding")
        name, expr = _declaration(node)
        key = _name(name, self.lang)
        if key in self.env:
            raise _Unknown("reassigned local")
        self.env[key] = _type(self.lang, node, self.visit(expr, 0), c_bool=self.c_bool)
        return None


class CallValues:
    """Evaluate selected numeric expressions, or outer calls in a selected unit."""

    def __init__(self, evaluator: Evaluator, resolver: DirectCalls, *, unit_for=None,
                 max_depth: int = 8, max_calls: int = 64):
        if evaluator is not resolver.ev:
            raise ValueError("direct calls belong to a different snapshot")
        if (type(max_depth) is not int or type(max_calls) is not int
                or not 1 <= max_depth <= 32 or not 1 <= max_calls <= 256):
            raise ValueError("expected max_depth in 1..32 and max_calls in 1..256")
        self.evaluator, self.resolver = evaluator, resolver
        self._unit_for = unit_for
        self.max_depth, self.max_calls = max_depth, max_calls
        self._memo = {}
        self._verified = set()
        self._locals = {}

    def _bindings(self, unit, lang):
        if self._unit_for:
            return self._unit_for(unit, lang).bindings
        if unit not in self._locals:
            if len(self._locals) >= 2048:
                raise _Unknown("caller binding limit exceeded")
            self._locals[unit] = Bindings(unit, lang)
        return self._locals[unit]

    def _check_unit(self, unit, lang):
        if unit in self._verified:
            return
        body = unit.child_by_field_name("body")
        if not body or unit.descendant_count > 1024 or unit.end_byte - unit.start_byte > 16_384:
            raise _Unknown("unsupported or oversized callee")
        if lang == "java" and any(modifier.type == "synchronized"
                                  for c in unit.named_children if c.type == "modifiers"
                                  for modifier in c.children):
            raise _Unknown("synchronized method")
        stack = [body]
        while stack:
            item = stack.pop()
            if item.type in _REJECT or item.type in FUNCTIONS or item.type.startswith("preproc_"):
                raise _Unknown("unsupported callee effects")
            stack.extend(item.named_children)
        if len(self._verified) < 2048:
            self._verified.add(unit)

    def _sites(self, node):
        body = node.child_by_field_name("body") or node
        if body.descendant_count > 8192:
            raise _Unknown("call site scan limit exceeded")
        sites, stack = [], [body]
        while stack:
            n = stack.pop()
            if n.type in CALLS:
                if len(sites) >= self.max_calls:
                    raise _Unknown("call site limit exceeded")
                sites.append(n)
            elif not n.is_extra and n.type not in _NESTED:
                stack.extend(reversed(n.named_children))
        return sites

    def apply_constants(self, file: str, node: Node, values: tuple) -> dict:
        """Apply one resolved call to already proven positional scalar inputs.

        The caller owns argument evaluation. The original syntax still determines
        dispatch, signature, source positions and the callee evaluation budget.
        """
        query = _Query(self)
        try:
            if (type(values) is not tuple or not isinstance(node, Node) or node.type not in _CALLS
                    or node.end_byte - node.start_byte > 16_384):
                raise _Unknown("expected a bounded call and a tuple of constants")
            query.spend()
            caller = _Frame(query, file, enclosing(node))
            value = query.invoke(caller, node, 0, constants=values)
            return dict(complete=True, reasons=[], kind=_KINDS[type(value)], value=value,
                        calls=[event.render() for event in query.calls])
        except (_Unknown, Unresolved) as exc:
            reason = str(exc)
        except (ValueError, OverflowError, RecursionError):
            reason = "unsupported or deeply nested call"
        return dict(complete=False, reasons=[reason], kind="unknown", calls=[event.render() for event in query.calls])

    def describe(self, file: str, node: Node) -> dict:
        query = _Query(self)
        is_unit = node.type in _UNITS
        kind = "call-sites" if is_unit else "unknown"
        sites, values, reasons = [], [], []
        try:
            root = self.evaluator.root_of(file)
            if root is None or (node != root and self.evaluator.exact_node(file, *node.byte_range) != node):
                raise _Unknown("selection outside this snapshot")
            if node.has_error or node.is_missing or self.evaluator.language_of(file) == "sql":
                raise _Unknown("invalid or unsupported call selection")
            unit = enclosing(node)
            frame = _Frame(query, file, unit)
            for expression in self._sites(node) if is_unit else (node,):
                try:
                    value = frame.visit(expression, 0)
                except (_Unknown, Unresolved) as exc:
                    reasons.append(str(exc))
                    if is_unit:
                        sites.append(dict(position(expression), kind="unknown"))
                else:
                    values.append(value)
                    if is_unit:
                        frame.applied[expression] = value
                        sites.append(dict(position(expression), kind=_KINDS[type(value)]))
                    else:
                        kind = _KINDS[type(value)]
        except _Unknown as exc:
            reasons.append(str(exc))
        except (ValueError, OverflowError, RecursionError):
            reasons.append("unsupported or deeply nested call")
        result = dict(complete=not reasons, reasons=list(dict.fromkeys(reasons)), kind=kind,
                      calls=[event.render() for event in query.calls])
        if is_unit:
            result["sites"] = sites
        if not reasons:
            result["value"] = values if is_unit else values[0]
        return result
