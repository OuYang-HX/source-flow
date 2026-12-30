"""Small source type facts with declaration identity and position-only evidence.

Type facts describe written declarations and a restricted set of expressions.
They do not verify assignments, perform coercions, or assert dynamic class identity.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from tree_sitter import Node

from .bindings import Bindings
from .direct_calls import DirectCalls, Unresolved, _require
from .engine import Evaluator
from .model import children
from .scalar import _JS, _NUMBER, scalar
from .structure import FUNCTIONS, enclosing, position
from .symbols import Owner

_PRIMITIVES = {
    "java": "byte short int long char float double boolean void",
    "python": "int bool float str",
    "c": "int char float double _Bool void",
    "cpp": "int char float double bool void",
    "go": "int int8 int16 int32 int64 uint uint8 uint16 uint32 uint64 uintptr byte rune float32 float64 string bool",
    "rust": "i8 i16 i32 i64 i128 isize u8 u16 u32 u64 u128 usize f32 f64 bool char",
    **{lang: "number boolean string void" for lang in _JS},
}
_PRIMITIVES = {lang: frozenset(names.split()) for lang, names in _PRIMITIVES.items()}
_KINDS = {name: kind for kind, names in {
    "boolean": "bool boolean _Bool", "string": "string str java.lang.String", "number": "number",
    "float": "float double f32 f64 float32 float64", "character": "char", "void": "void",
    "custom": "custom",
}.items() for name in names.split()}
_NOMINAL = {"class_declaration", "class_definition", "interface_declaration", "class_specifier",
            "struct_item", "struct_specifier", "type_spec"}
_ALIASES = {"type_alias", "type_alias_declaration", "type_item", "type_definition", "alias_declaration"}
_CALLS = {"method_invocation", "call_expression", "call"}
_CONSTRUCTION = {"object_creation_expression": "type", "new_expression": "constructor",
                 "composite_literal": "type", "struct_expression": "name", "compound_literal_expression": "type"}


@dataclass(frozen=True, slots=True)
class _Type:
    token: str  # Closed vocabulary. Never a user-defined name.
    evidence: tuple[tuple[str, Node, str], ...]
    identity: Owner | Node | None = None
    hint: bool = False

    @property
    def key(self):
        return self.token, self.identity

    def via(self, file, node, role, *, hint=False):
        return _Type(self.token, ((file, node, role), *self.evidence), self.identity, self.hint or hint)

    def render(self):
        reasons = ["Python annotation is not a proven type"] if self.hint else []
        return dict(complete=not reasons, reasons=reasons, kind=_KINDS.get(self.token, "integer"),
                    type=self.token, basis=self.evidence[0][2],
                    evidence=[dict(position(n), file=f, role=role) for f, n, role in self.evidence])


def _unknown(reason):
    return dict(complete=False, reasons=[reason], kind="unknown", evidence=[])


def _one(node):
    _require(node and node.child_count <= 32, "expected a single type or expression")
    parts = children(node)
    _require(len(parts) == 1, "expected a single type or expression")
    return parts[0]


def _literal(lang, node):
    kind = node.type
    if kind in {"true", "false", "boolean_literal"}:
        if lang == "go":
            _require(scalar(node, lang)["complete"], "possibly shadowed boolean")
        return "boolean" if lang in _JS or lang == "java" else "bool"
    if kind in {"string", "string_literal", "interpreted_string_literal", "raw_string_literal"}:
        if lang == "java":
            return "java.lang.String"
        if lang == "python":
            _require(node.text[:1] in {b"'", b'"'}, "unsupported string prefix")
            return "str"
        if lang in _JS or lang == "go":
            return "string"
    if lang == "java" and kind == "character_literal":
        return "char"
    if kind not in _NUMBER:
        return None
    _require(node.end_byte - node.start_byte <= 80, "oversized numeric literal")
    if lang == "java":
        token = node.text.lower().replace(b"_", b"")
        if kind == "decimal_floating_point_literal":
            return "float" if token.endswith(b"f") else "double"
        long = token.endswith(b"l")
        base = {"hex_integer_literal": 16, "binary_integer_literal": 2, "octal_integer_literal": 8}.get(kind, 10)
        bits = (64 if long else 32) - (base == 10)
        _require(int(token.removesuffix(b"l"), base) < 1 << bits, "integer literal out of range")
        return "long" if long else "int"
    fact = scalar(node, lang)
    _require(fact["complete"] and fact["kind"] in {"integer", "float"}, "unsupported numeric literal")
    if lang in _JS:
        return "number"
    if lang == "rust":
        return fact["kind"]  # Unsuffixed numeric literals are context-dependent.
    if fact["kind"] == "integer":
        return "int"
    return {"go": "float64", "python": "float"}.get(lang, "double")


def _parts(decl: Node, lang: str):
    """A simple binding's explicit type node and initializer (if any)."""
    parent = decl.parent
    kind = parent.type
    if kind == "variable_declarator":
        _require(not parent.child_by_field_name("dimensions"), "array declarator")
        stmt = parent.parent if lang == "java" else parent
        return stmt.child_by_field_name("type"), parent.child_by_field_name("value")
    if kind == "init_declarator":
        return parent.parent.child_by_field_name("type"), parent.child_by_field_name("value")
    if kind == "expression_list" and parent.parent.type == "short_var_declaration":
        return None, _one(parent.parent.child_by_field_name("right"))
    if kind == "assignment":
        return parent.child_by_field_name("type"), parent.child_by_field_name("right")
    if kind in {"formal_parameter", "required_parameter", "typed_parameter", "typed_default_parameter",
                "parameter_declaration", "parameter", "let_declaration", "const_item", "declaration",
                "var_spec", "const_spec"}:
        _require(not parent.child_by_field_name("dimensions"), "array declarator")
        return parent.child_by_field_name("type"), parent.child_by_field_name("value")
    raise Unresolved("missing or unsupported type declaration")


@dataclass(slots=True)
class TypeCache:
    """Snapshot indexes without a back-reference to the call resolver."""
    bindings: dict = field(default_factory=dict)
    tables: dict = field(default_factory=dict)
    writes: dict = field(default_factory=dict)
    java_ok: bool | None = None


class TypeFacts:
    """Lazy per-snapshot declaration indexes. Query state never crosses selections."""

    def __init__(self, evaluator: Evaluator, resolver: DirectCalls, *, unit_for=None, _cache=None):
        if evaluator is not resolver.ev:
            raise ValueError("direct calls belong to a different snapshot")
        self.ev, self.resolver, self._unit_for = evaluator, resolver, unit_for
        self._cache = _cache or TypeCache()
        self._bindings, self._tables, self._writes = self._cache.bindings, self._cache.tables, self._cache.writes

    def _java_index(self):
        index = self.resolver._index("java")
        if self._cache.java_ok is None:
            self._cache.java_ok = all(self.ev.root_of(f) is not None for f in self.ev.files()
                                if self.ev.language_of(f) == "java")
        _require(self._cache.java_ok, "incomplete Java type context")
        return index

    def _go_builtin(self, file, name):
        index = self.resolver._index("go")
        _require(file in index.tables and name not in index.tables[file] and
                 name.encode() not in index.imports.get(file, ()), "shadowed or uncertain Go builtin")

    def _locals(self, unit, lang):
        if self._unit_for:
            try:
                return self._unit_for(unit, lang).bindings
            except ValueError:
                raise Unresolved("type binding limit exceeded") from None
        if unit not in self._bindings:
            _require(len(self._bindings) < 2048, "type binding limit exceeded")
            self._bindings[unit] = Bindings(unit, lang)
        return self._bindings[unit]

    def _table(self, file):
        if file not in self._tables:
            root = self.ev.root_of(file)
            _require(len(self._tables) < 2048 and root.child_count <= 4096, "type index limit exceeded")
            table = {}
            pending = list(root.named_children)
            budget = 4096
            while pending:
                node = pending.pop()
                budget -= 1
                _require(budget >= 0, "type index limit exceeded")
                if node.type in {"export_statement", "type_declaration"}:
                    _require(node.named_child_count + len(pending) <= budget, "type index limit exceeded")
                    pending.extend(node.named_children)
                elif node.type in _NOMINAL | _ALIASES:
                    name = node.child_by_field_name("name") or node.child_by_field_name("declarator")
                    if name and name.type in {"type_identifier", "identifier"} and name.end_byte - name.start_byte <= 256:
                        table[name.text] = None if name.text in table else node
            self._tables[file] = table
        return self._tables[file]

    def _ecma_class(self, file, hint, decl):
        """A constructor may have been reassigned outside the selected function."""
        from .ecma import WRITES, _write_names
        if file not in self._writes:
            root = self.ev.root_of(file)
            _require(root.descendant_count <= 16_384 and root.end_byte - root.start_byte <= 512 * 1024
                     and len(self._writes) < 1024,
                     "constructor binding limit exceeded")
            pending, writes, budget = [root], set(), 32_768
            while pending:
                item = pending.pop()
                _require(item.type != "with_statement" and not (
                    item.type == "identifier" and (item.text == b"eval" or b"\\" in item.text)
                ), "dynamic constructor binding")
                if item.type in WRITES or item.type == "variable_declarator":
                    budget -= item.descendant_count
                    _require(budget >= 0, "constructor binding limit exceeded")
                    writes.update(_write_names(item))
                pending.extend(item.named_children)
            self._writes[file] = writes
        _require(decl.type == "class_declaration" and hint.text.decode() not in self._writes[file]
                 and not any(c.type in {"class_heritage", "decorator"} for c in decl.named_children),
                 "unsupported or rebound constructor")

    def describe(self, file: str, node: Node) -> dict:
        try:
            root = self.ev.root_of(file)
            lang = self.ev.language_of(file)
            _require(root and isinstance(node, Node) and
                     (root == node or self.ev.exact_node(file, *node.byte_range) == node),
                     "selection outside this snapshot")
            _require(lang in _PRIMITIVES and not node.has_error, "unsupported type selection")
            query = _Inference(self)
            if node.type in FUNCTIONS or node == root:
                return query.unit(file, node, lang)
            return query.expr(file, node).render()
        except Unresolved as exc:
            return _unknown(str(exc))
        except (ValueError, RecursionError, OverflowError):
            return _unknown("unsupported or deeply nested type")


class _Inference:
    """A bounded type derivation shared by reports and exact Java dispatch."""

    max_depth = 16

    def __init__(self, owner: TypeFacts):
        self.owner = owner
        self.ev = owner.ev
        self.work = 1024

    def _step(self, depth):
        self.work -= 1
        _require(self.work >= 0 and depth <= self.max_depth, "type inference limit exceeded")

    def declared(self, file, hint, depth=0):
        self._step(depth)
        lang = self.ev.language_of(file)
        _require(hint and hint.end_byte - hint.start_byte <= 256, "missing or oversized type")
        if hint.type in {"type", "type_annotation", "type_descriptor"}:
            hint = _one(hint)
        if hint.type in {"struct_specifier", "class_specifier"}:
            hint = hint.child_by_field_name("name")
        _require(hint and hint.type in {"type_identifier", "identifier", "predefined_type", "primitive_type",
                                        "boolean_type", "integral_type", "floating_point_type", "void_type",
                                        "scoped_type_identifier"}, "unsupported type syntax")
        token = hint.text.decode()
        evidence = ((file, hint, "declared"),)
        if token in _PRIMITIVES[lang]:
            if lang == "go":
                self.owner._go_builtin(file, token)
            elif lang == "c" and token == "_Bool":
                _require(self.ev._c_bool_context(file, token), "uncertain C boolean type")
            elif lang == "rust":
                _require(hint.text not in self.owner._table(file), "shadowed primitive type")
            return _Type(token, evidence, hint=lang == "python")
        if lang == "java":
            index = self.owner._java_index()
            source = index.owner(file, hint)
            _require(isinstance(source, Owner), "unsupported type context")
            target = index.declared_type(source, token)
            if target == "java.lang.String":
                return _Type(target, evidence)
            _require(isinstance(target, Owner), "unresolved or ambiguous class")
            path = self.owner.resolver._locations[target.node.parent]
            return _Type("custom", (*evidence, (path, target.node, "class")), target)
        decl = self.owner._table(file).get(hint.text)
        _require(decl and not decl.child_by_field_name("type_parameters"), "unresolved or ambiguous type")
        _require(not enclosing(hint).child_by_field_name("type_parameters"), "possible generic type shadow")
        if lang in {"c", "cpp"}:
            _require(decl.start_byte < hint.start_byte, "missing preceding declaration")
        if decl.type in _ALIASES:
            aliased = decl.child_by_field_name("type") or decl.child_by_field_name("value")
            return self.declared(file, aliased, depth + 1).via(file, decl, "alias")
        return _Type("custom", (*evidence, (file, decl, "class")), decl, lang == "python")

    def binding(self, file, node, depth=0):
        lang = self.ev.language_of(file)
        bindings = self.owner._locals(enclosing(node), lang)
        _require(not bindings.issues, "uncertain local bindings")
        decl = bindings.declaration(node)
        _require(decl and decl.start_byte <= node.start_byte, "missing local binding")
        hint, initial = _parts(decl, lang)
        if hint and not (hint.end_byte - hint.start_byte <= 4 and
                         ((lang == "java" and hint.text == b"var") or (lang == "cpp" and hint.text == b"auto"))):
            return self.declared(file, hint, depth + 1).via(file, decl, "annotation" if lang == "python" else "declared")
        if node != decl and lang in _JS | {"python"}:
            initial = bindings.initializer(node)
        _require(initial and (node == decl or initial.end_byte <= node.start_byte), "missing or mutable initializer")
        return self.expr(file, initial, depth + 1).via(file, decl, "initializer")

    def returns(self, file, node, depth=0):
        lang = self.ev.language_of(file)
        if lang in {"c", "cpp"}:
            decl = node.child_by_field_name("declarator")
            _require(decl and decl.type == "function_declarator", "indirect return type")
        field = {"java": "type", "c": "type", "cpp": "type", "go": "result"}.get(lang, "return_type")
        hint = node.child_by_field_name(field)
        if hint:
            _require(not node.child_by_field_name("dimensions"), "array return")
            result = self.declared(file, hint, depth + 1)
            return result.via(file, hint, "annotation") if lang == "python" else result
        _require(lang in _JS | {"python"}, "missing return type")
        body = node.child_by_field_name("body")
        _require(body and body.descendant_count <= 1024 and
                 not any(c.type in {"async", "*"} for c in node.children), "unsupported function return")
        if body.type in {"statement_block", "block"}:
            statements = children(body)
            _require(0 < len(statements) <= 32, "unsupported return body")
            for stmt in statements[:-1]:
                _require(stmt.type == "lexical_declaration" or (
                    lang == "python" and stmt.type == "expression_statement" and _one(stmt).type == "assignment"
                ), "unsupported before return")
            stmt = statements[-1]
            _require(stmt.type == "return_statement", "expected a single direct return")
            body = _one(stmt)
        return self.expr(file, body, depth + 1).via(file, body, "return")

    def expr(self, file, node, depth=0):
        self._step(depth)
        lang = self.ev.language_of(file)
        kind = node.type
        _require(node.end_byte - node.start_byte <= 16_384 and node.child_count <= 256, "oversized type expression")
        if kind == "identifier":
            return self.binding(file, node, depth)
        if kind in {"parenthesized_expression", "expression_list", "return_statement", "return_expression"}:
            return self.expr(file, _one(node), depth + 1)
        if token := _literal(lang, node):
            if lang == "go" and kind in {"true", "false"}:
                self.owner._go_builtin(file, kind)
            elif lang == "c" and kind in {"true", "false"}:
                _require(self.ev._c_bool_context(file, kind), "possibly shadowed C boolean literal")
            return _Type(token, ((file, node, "literal"),))
        if kind in _CONSTRUCTION:
            _require(not node.child_by_field_name("type_arguments") and not any(
                c.type == "class_body" for c in node.named_children), "unsupported constructor")
            hint = node.child_by_field_name(_CONSTRUCTION[kind])
            if lang in _JS:
                bindings = self.owner._locals(enclosing(node), lang)
                _require(hint and hint.type == "identifier" and not bindings.issues
                         and not bindings.declaration(hint), "uncertain constructor binding")
            result = self.declared(file, hint, depth + 1)
            _require(result.identity is not None, "unsupported constructor type")
            if lang in _JS:
                self.owner._ecma_class(file, hint, result.identity)
            return result.via(file, node, "construction")
        if kind in _CALLS:
            target = self.owner.resolver.resolve(file, node)
            return self.returns(target.file, target.unit, depth + 1).via(file, node, "call")
        if kind in {"binary_expression", "binary_operator"}:
            return self._binary(file, node, lang, depth)
        if kind in {"unary_expression", "unary_operator"}:
            parts = [c for c in node.children if not c.is_extra]
            _require(len(parts) == 2 and parts[0].type in {"-", "+"}, "unsupported unary type")
            arg = self.expr(file, parts[1], depth + 1)
            _require(arg.token in {"int", "long", "double", "float", "number", "i32", "f64"},
                     "unsupported unary conversion")
            return arg.via(file, node, "operator")
        if kind in {"type_identifier", "predefined_type", "primitive_type", "boolean_type",
                    "integral_type", "floating_point_type", "void_type", "type_annotation", "type"}:
            return self.declared(file, node, depth)
        raise Unresolved("unsupported type expression")

    def _binary(self, file, node, lang, depth):
        parts = [c for c in node.children if not c.is_extra]
        _require(len(parts) == 3, "unsupported operator syntax")
        a = self.expr(file, parts[0], depth + 1)
        b = self.expr(file, parts[2], depth + 1)
        op = parts[1].type
        _require(a.key == b.key and a.token in {"int", "long", "double", "float", "number", "i32", "f64",
                                                "float64", "boolean", "bool"}, "unmodeled operand conversion")
        token = a.token
        if op in {"==", "!=", "===", "!==", "<", "<=", ">", ">="}:
            token = "int" if lang == "c" else "boolean" if lang == "java" or lang in _JS else "bool"
        else:
            _require(op in {"+", "-", "*", "/", "%"} and token not in {"boolean", "bool"},
                     "unsupported arithmetic type")
            if lang == "python" and op == "/":
                token = "float"
        evidence = tuple(dict.fromkeys(((file, node, "operator"), *a.evidence, *b.evidence)))
        _require(len(evidence) <= 32, "type evidence limit exceeded")
        return _Type(token, evidence, hint=a.hint or b.hint)

    def unit(self, file, node, lang):
        bindings = self.owner._locals(node, lang)
        entries = bindings.locals_in_order()
        reasons = ["uncertain local bindings"] if bindings.issues else []
        if len(entries) > 64:
            reasons.append("type binding limit exceeded")
        result = dict(kind="bindings", bindings=[])
        for decl, _, _, _ in entries[:64]:
            try:
                item = self.binding(file, decl).render()
            except Unresolved as exc:
                item = _unknown(str(exc))
            reasons.extend(item["reasons"])
            result["bindings"].append(dict(position(decl), **item))
        if node.type in FUNCTIONS:
            try:
                result["returnType"] = self.returns(file, node).render()
            except Unresolved as exc:
                result["returnType"] = _unknown(str(exc))
            reasons.extend(result["returnType"]["reasons"])
        return dict(result, complete=not reasons, reasons=list(dict.fromkeys(reasons)))
