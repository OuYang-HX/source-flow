"""Bounded lexical declarations and direct identifier accesses in one syntax unit."""
from __future__ import annotations

from dataclasses import dataclass, field
from unicodedata import normalize

from tree_sitter import Node

from .languages import LANGUAGES
from .review_scope import _CONTAINERS, _FUNCTIONS

_ECMA = {"javascript", "typescript", "tsx", "arkts"}
_HOISTED = _ECMA | {"python"}
_EXCLUDED = {"attribute": "attribute", "field_access": "field", "method_invocation": "name",
             "keyword_argument": "name", "qualified_identifier": "name", "scoped_identifier": "name"}
_NAMES = {"identifier", "shorthand_property_identifier", "shorthand_field_identifier"}
_NESTED = _FUNCTIONS | _CONTAINERS | {
    "lambda", "lambda_expression", "func_literal", "closure_expression", "class_body",
}
_ITERATORS = {"enhanced_for_statement", "for_in_statement", "for_expression", "for_range_loop"}
_BLOCKS = _ITERATORS | {"block", "statement_block", "compound_statement", "for_statement",
                        "if_statement", "catch_clause", "while_statement"}
_WRITES = {"assignment", "assignment_expression", "assignment_statement", "augmented_assignment",
           "augmented_assignment_expression", "compound_assignment_expr"}
_UPDATES = {"update_expression", "inc_statement", "dec_statement"}
_UNCERTAIN = {
    "global_statement", "nonlocal_statement", "delete_statement", "named_expression",
    "with_statement", "except_clause", "match_statement", "match_expression", "let_condition",
    "import_statement", "import_from_statement", "generator_expression", "list_comprehension",
    "set_comprehension", "dictionary_comprehension", "macro_invocation", "goto_statement",
    "switch_expression", "switch_statement", "switch_block", "expression_switch_statement",
    "type_switch_statement", "select_statement", "catch_clause",
    "use_declaration", "using_declaration", "type_declaration", "alias_declaration", "static_item",
    "instanceof_expression", "resource", "asm_statement", "gnu_asm_expression",
}


def _pos(node: Node) -> dict:
    return {"line": node.start_point.row + 1, "byteOffset": {"start": node.start_byte, "end": node.end_byte}}


def _one(node: Node | None) -> Node | None:
    while node is not None and node.type in {"expression_list", "parenthesized_expression"}:
        if node.named_child_count != 1:
            break
        node = node.named_child(0)
    return node


@dataclass(eq=False, slots=True)
class _Symbol:
    name: str
    kind: str
    declaration: Node
    scope: Node
    value: Node | None
    direct: bool
    visible: int
    reads: list[Node] = field(default_factory=list)
    writes: list[Node] = field(default_factory=list)


class Bindings:
    """Index one function or module. Never descend into a different function."""

    _scopes = _BLOCKS
    _nested = _NESTED

    def __init__(self, unit: Node, lang: str, *, max_nodes: int = 12_000):
        self.unit, self.lang = unit, lang
        self.body = unit.child_by_field_name("body") or unit
        self.exhausted = False
        self._issues: set[str] = set()
        self._catch_names = None
        self._symbols: dict[tuple[Node, str], _Symbol] = {}
        self._refs: dict[Node, _Symbol] = {}
        self._writes: dict[Node, bool] = {}  # True for read-modify-write.
        self._parent: dict[Node, Node] = {}
        if lang not in LANGUAGES or lang == "sql":
            self._issues.add("unsupported binding language")
        elif unit.has_error:
            self._issues.add("syntax errors")
        elif unit.descendant_count > max_nodes or unit.end_byte - unit.start_byte > 512 * 1024:
            self.exhausted = True
            self._issues.add("binding unit limit exceeded")
        else:
            self._parameters()
            self._index()

    def _private_prefix(self) -> str:
        """Only variable bindings use this spelling. Nested functions inherit it."""
        if hasattr(self, "_python_prefix"):
            return self._python_prefix
        self._python_prefix = ""
        owner = self.unit
        for _ in range(96):
            if owner is None:
                return ""
            if owner.type == "class_definition":
                ident = owner.child_by_field_name("name")
                if not ident or ident.is_missing:
                    self._issues.add("missing Python class name")
                    return ""
                if ident.end_byte - ident.start_byte > 256:
                    break
                name = normalize("NFKC", ident.text.decode("utf-8")).lstrip("_")
                self._python_prefix = "_" + name if name else ""
                return self._python_prefix
            owner = owner.parent
        self.exhausted = True
        self._issues.add("private binding scope limit exceeded")
        return ""

    def _name(self, node: Node) -> str:
        if node.end_byte - node.start_byte > 256:
            self.exhausted = True
            self._issues.add("identifier length limit exceeded")
            return ""
        name = node.text.decode("utf-8")
        if "\\" in name:
            self._issues.add("escaped identifier")
            return ""
        if self.lang == "python":
            name = normalize("NFKC", name)
            if name.startswith("__") and not name.endswith("__"):
                prefix = self._private_prefix()
                if prefix and len(prefix) + len(name) > 255:
                    # Truncation of very long private names is implementation defined.
                    self.exhausted = True
                    self._issues.add("private binding length limit exceeded")
                    return ""
                return prefix + name
            return name
        if self.lang == "rust":
            return normalize("NFC", name.removeprefix("r#"))
        return name

    def _declare(self, target, scope, stmt=None, value=None, *, eligible=True, iteration=None):
        if target is None or target.type != "identifier":
            self._issues.add("unsupported binding pattern")
            return
        name = self._name(target)
        if not name or (name == "_" and self.lang == "go"):
            return
        if (scope, name) in self._symbols:
            if self.lang == "python" and stmt is not None:
                self._writes[target] = False
            else:
                self._issues.add("multiple declarations in one scope")
            return
        parameter = stmt is None
        parent = None if parameter else stmt.parent
        if parent is not None and parent.type == "statement_list":
            parent = parent.parent
        direct = eligible and parent == scope and scope.type not in {
            "if_statement", "for_statement", "while_statement",
        }
        visible = target.start_byte
        if iteration is not None and self.lang not in _HOISTED:
            visible = iteration.end_byte
        elif self.lang in {"go", "rust"} and value is not None:
            visible = value.end_byte
        symbol = _Symbol(name, "parameter" if parameter else "local", target, scope, value, direct, visible)
        if value is not None or iteration is not None:
            symbol.writes.append(target)
        self._symbols[scope, name] = self._refs[target] = symbol

    def _parameters(self):
        if self.unit == self.body:
            return
        signature = self.unit
        if self.lang in {"c", "cpp"}:
            signature = signature.child_by_field_name("declarator")
            while signature is not None and signature.type != "function_declarator":
                signature = signature.child_by_field_name("declarator")
            if signature is None:
                self._issues.add("unsupported function declarator")
                return
        if single := signature.child_by_field_name("parameter"):
            self._declare(single, self.body)
        for key in ("parameters", "receiver", "result"):
            params = signature.child_by_field_name(key)
            if not params or key == "result" and params.type != "parameter_list":
                continue
            if params.type == "identifier":
                self._declare(params, self.body)
                continue
            for p in params.named_children:
                if p.is_extra or p.type in {"positional_separator", "keyword_separator", "self_parameter"}:
                    continue
                if self.lang == "go":
                    for name in p.children_by_field_name("name"):
                        self._declare(name, self.body)
                    continue
                if self.lang in {"c", "cpp"}:
                    name = p.child_by_field_name("declarator")
                    if name is None:  # e.g. (void)
                        continue
                    while name is not None and name.type in {"pointer_declarator", "reference_declarator"}:
                        name = name.child_by_field_name("declarator") or name.named_child(0)
                else:
                    name = (p.child_by_field_name("name") or p.child_by_field_name("pattern")
                            or p.child_by_field_name("left") or p)
                    if name.type == "spread_parameter":
                        name = name.named_child(name.named_child_count - 1).child_by_field_name("name")
                    while name is not None and name.type in {
                        "typed_parameter", "rest_pattern", "list_splat_pattern", "dictionary_splat_pattern",
                    }:
                        name = name.named_child(0)
                self._declare(name, self.body)

    def _catch(self, node):
        """Keep the handler name local. It has no expression initializer."""
        get = node.child_by_field_name
        if self.lang in _ECMA:
            target = get("parameter")
            if target is None:
                return all(c.is_extra or c==get("body") for c in node.named_children)
        elif self.lang=="java":
            formal = next((c for c in node.named_children if c.type=="catch_formal_parameter"),None)
            target = formal and formal.child_by_field_name("name")
        elif self.lang=="cpp":
            params = get("parameters")
            items = [c for c in params.children if not c.is_extra] if params else []
            if len(items)!=3:
                return False
            item = items[1]
            if item.type=="...":
                return True
            if item.type!="parameter_declaration":
                return False
            target = item.child_by_field_name("declarator")
            typ = item.child_by_field_name("type")
            if not typ or typ.type!="primitive_type" or any(
                    c not in (typ,target) and not c.is_extra for c in item.named_children):
                return False
            if not target:
                return True
        else:
            return False
        if not target or target.type!="identifier":
            return False
        if self.lang in _ECMA:
            if self._catch_names is None:
                self._catch_names = set()
            self._catch_names.add(self._name(target))
        self._declare(target,node,node,eligible=False)
        return True

    def _statement(self, node: Node, scope: Node):
        kind = node.type
        # These contribute only through their children. The indexer still
        # visits every operand, including nested declarations and writes.
        if kind in {"block", "statement_block", "compound_statement", "return_statement",
                    "return_expression", "expression_statement", "binary_operator",
                    "binary_expression", "parenthesized_expression", "integer", "number",
                    "number_literal", "decimal_integer_literal", "integer_literal", "string",
                    "string_literal", "string_content", "true", "false"}:
            return
        get = node.child_by_field_name
        if kind == "variable_declarator":
            stmt = node.parent
            if stmt.type == "variable_declaration":  # JS var
                # A var initializer under a same-named catch can update the
                # handler slot even though the declaration is function-scoped.
                if self._catch_names and get("name") and self._name(get("name")) in self._catch_names:
                    ancestor = scope
                    while ancestor is not None and ancestor!=self.body:
                        if ancestor.type=="catch_clause" and (ancestor,self._name(get("name"))) in self._symbols:
                            self._issues.add("ambiguous catch var initializer")
                            break
                        ancestor = self._parent.get(ancestor)
                scope = self.body
            self._declare(get("name"), scope, stmt, get("value"))
        elif kind in {"const_item", "let_declaration"}:
            self._declare(get("name") or get("pattern"), scope, node, get("value"))
        elif kind in {"short_var_declaration", "var_spec", "const_spec"}:
            if kind == "short_var_declaration":
                self._declare(_one(get("left")), scope, node, _one(get("right")))
            elif len(node.children_by_field_name("name")) == 1:
                self._declare(get("name"), scope, node.parent, _one(get("value")))
            else:
                self._issues.add("multiple declaration targets")
        elif kind == "enumerator" and self.lang == "c":
            # An enumerator shadows an ordinary name in the containing block.
            # Keep its own slot without trying to fold enum values.
            self._declare(get("name"), scope, node, eligible=False)
        elif kind == "declaration" and self.lang in {"c", "cpp"}:
            qualifiers = {c.text for c in node.named_children if c.type == "type_qualifier"}
            fixed = bool(qualifiers & {b"const", b"constexpr"}) or any(c.type == "constexpr" for c in node.children)
            eligible = b"volatile" not in qualifiers and (fixed or self.lang == "c")
            for decl in node.children_by_field_name("declarator"):
                name = decl.child_by_field_name("declarator") if decl.type == "init_declarator" else decl
                if name is not None and name.type in {"pointer_declarator", "reference_declarator"}:
                    self._issues.add("possible alias")
                    name = name.child_by_field_name("declarator") or name.named_child(0)
                self._declare(name, scope, node, decl.child_by_field_name("value"), eligible=eligible)
        elif kind in _WRITES or kind in _UPDATES:
            left = _one(get("left") or get("argument") or node.named_child(0))
            if left is not None and left.type == "identifier":
                if kind == "assignment" and self.lang == "python":
                    self._declare(left, scope, node.parent, get("right"))
                else:
                    op = get("operator")
                    self._writes[left] = (kind in _UPDATES or kind.startswith(("augmented", "compound"))
                                          or (op is not None and op.type != "="))
            elif (left is not None and left.type in {"pointer_expression", "unary_expression"}
                  and left.child_count >= 2 and left.child(0).type == "*"):
                # A store through p reads the binding p, it does not reassign it.
                self._issues.add("possible alias")
            elif left is None or left.type not in {
                "attribute", "field_access", "member_expression", "field_expression", "selector_expression",
                "subscript", "subscript_expression", "index_expression", "array_access",
            }:
                self._issues.add("unsupported write target")
        elif kind in _ITERATORS or kind == "range_clause" or kind == "for_statement" and self.lang == "python":
            target = get("left") or get("name") or get("pattern") or get("declarator")
            if target is None:  # Go can iterate without binding a variable.
                return
            assign = ((kind == "for_in_statement" and get("kind") is None)
                      or (kind == "range_clause" and any(c.type == "=" for c in node.children)))
            if get("kind") and get("kind").type == "var":
                scope = self.body
            targets = target.named_children if target.type == "expression_list" else [target]
            for name in targets:
                if assign and name.type == "identifier":
                    self._writes[name] = False
                else:
                    self._declare(name, scope, node, iteration=get("right") or get("value"))
        elif kind=="catch_clause" and scope==node and self._catch(node):
            return
        elif kind in _UNCERTAIN or kind.startswith("preproc_"):
            self._issues.add("unsupported binding construct: " + kind)
        elif (kind in {"reference_expression", "reference_declarator"}
              or kind in {"pointer_expression", "unary_expression"} and get("operator")
              and get("operator").type == "&"):
            self._issues.add("possible alias")
        elif kind in {"call", "call_expression"} and self.lang in _HOISTED:
            fn = _one(get("function"))
            if fn and fn.type == "identifier" and self._name(fn) in {"eval", "exec"}:
                self._issues.add("dynamic binding")

    def _index(self):
        pending = [(self.body, self.body, 0)]
        uses = []
        while pending:
            node, scope, depth = pending.pop()
            if depth > 96:
                self.exhausted = True
                self._issues.add("binding depth limit exceeded")
                return
            kind = node.type
            if node != self.unit and kind in self._nested:
                self._issues.add("nested declaration omitted")
                continue
            if node.is_extra or kind in {"type", "type_annotation"}:
                continue
            if node != self.body and self.lang != "python" and kind in self._scopes:
                self._parent[node] = scope
                scope = node
            if kind in _NAMES:
                if node not in self._refs and not self._nonlocal_name(node):
                    uses.append((node, scope))
            else:
                self._statement(node, scope)
                if node.named_child_count:
                    for c in reversed(node.named_children):
                        pending.append((c, scope, depth + 1))
        # Resolve after collecting declarations, so an inner JS binding cannot
        # accidentally read its outer namesake before its own initialization.
        for node, scope in uses:
            name = self._name(node)
            while scope is not None:
                symbol = self._symbols.get((scope, name))
                if symbol:
                    if symbol.visible <= node.start_byte or self.lang in _HOISTED:
                        self._refs[node] = symbol
                        if node in self._writes:
                            symbol.writes.append(node)
                        if self._writes.get(node, True):
                            symbol.reads.append(node)
                        break
                scope = self._parent.get(scope)

    @staticmethod
    def _nonlocal_name(node):
        parent = node.parent
        if not parent:
            return False
        return parent.type in _EXCLUDED and parent.child_by_field_name(_EXCLUDED[parent.type]) == node

    def _stable(self, symbol):
        return (not self._issues and symbol.direct and symbol.value is not None
                and symbol.writes == [symbol.declaration]
                and (not symbol.reads or symbol.reads[0].start_byte >= symbol.value.end_byte)
                and not (self.unit == self.body and self.lang in {"go", "c", "cpp", "rust", "java"}))

    @property
    def issues(self) -> frozenset[str]:
        return frozenset(self._issues)

    def declaration(self, identifier: Node) -> Node | None:
        """Identity, not spelling, distinguishes shadowed locals."""
        symbol = self._refs.get(identifier)
        return symbol.declaration if symbol else None

    def external_writes(self):
        """Identifier stores in this body without a declaration in this unit."""
        return tuple(node for node in self._writes if node not in self._refs)

    def locals_in_order(self) -> tuple[tuple[Node, str, Node, int], ...]:
        """Declaration, display name, lexical scope and start of visibility."""
        return tuple((s.declaration, s.name, s.scope, s.visible) for s in self._symbols.values())

    def references(self):
        """Lexical identities and their original uses in source order, without JSON conversion."""
        for symbol in self._symbols.values():
            yield (symbol.declaration, symbol.kind, tuple(symbol.reads), tuple(symbol.writes))

    def unchanged_parameter(self, identifier: Node) -> bool:
        symbol = self._refs.get(identifier)
        return bool(symbol and symbol.kind == "parameter" and not symbol.writes and not self._issues)

    def initializer(self, identifier: Node) -> Node | None:
        """Return a unique dominating initializer for a direct read, if known."""
        symbol = self._refs.get(identifier)
        if symbol and identifier != symbol.declaration and self._stable(symbol):
            return symbol.value
        return None

    def describe(self, node: Node) -> dict:
        """Return local bindings touched by a selection, or all bindings for the unit."""
        reasons = set(self._issues)
        if node == self.unit:
            selected = self._symbols.values()
        elif node.type in _NAMES:
            selected = [self._refs[node]] if node in self._refs else []
            if not selected:
                reasons.add("no local binding")
        else:
            selected = {s for n, s in self._refs.items()
                        if node.start_byte <= n.start_byte and n.end_byte <= node.end_byte}
            selected = sorted(selected, key=lambda s: s.declaration.start_byte)
        result, remaining = [], 512
        for s in selected:
            if len(result) >= 96:
                reasons.add("binding result limit exceeded")
                break
            item = dict(name=s.name, kind=s.kind, declaration=_pos(s.declaration), scope=_pos(s.scope),
                        stable=self._stable(s))
            if s.value is not None:
                item["initializer"] = _pos(s.value)
            for field_name, references in (("reads", s.reads), ("writes", s.writes)):
                if len(references) > remaining:
                    reasons.add("binding result limit exceeded")
                item[field_name] = [_pos(n) for n in references[:remaining]]
                remaining = max(0, remaining - len(references))
            result.append(item)
        return {"complete": not reasons, "reasons": sorted(reasons), "symbols": result}
