"""Structural first reads of a completed direct local write, with source evidence."""
from __future__ import annotations

import re
from typing import NamedTuple

from tree_sitter import Node

from .model import children
from .predicates import parts
from .read_obligations import _outer
from .scoped_symbols import ScopedBindings
from .structure import position
from .uses import (_BOOLEAN, _EMPTY, _WORK, _Expression, _Query, _Unknown, _binary,
                   _choice, _require)


_ECMA = {"javascript", "typescript", "tsx", "arkts"}
_NATIVE = {"c", "cpp", "rust"}
_OWNERS = {"java": "method_declaration", "go": "function_declaration", "rust": "function_item",
           "python": "function_definition", "c": "function_definition", "cpp": "function_definition",
           **dict.fromkeys(_ECMA, "function_declaration")}
_LIMIT = "local read syntax budget exceeded"
_TYPES = {
    "integral_type": {b"int"}, "boolean_type": {b"boolean"}, "void_type": {b"void"},
    "type": {b"int", b"bool", b"None"}, "type_identifier": {b"int", b"bool"},
    "primitive_type": {b"int", b"bool", b"_Bool", b"i32", b"void"},
    "predefined_type": {b"number", b"boolean", b"void"},
}
_NUMBERS = {"number", "number_literal", "int_literal", "integer", "integer_literal", "decimal_integer_literal"}
_TRUTH = {"true", "false", "boolean_literal"}
_GROUP = {"parenthesized_expression", "condition_clause", "expression_list"}
_BINARY = {"binary_expression", "binary_operator", "boolean_operator", "comparison_operator"}
_UNARY = {"unary_expression", "unary_operator", "not_operator"}
_CHOICE = {"conditional_expression", "ternary_expression"}
# Positive grammar also covers regions before the selected store and beyond
# the first read. A dropped wrapper or a hidden alias there is still relevant.
_SYNTAX = _NUMBERS | _TRUTH | _GROUP | _BINARY | _UNARY | _CHOICE | _TYPES.keys() | {
    "identifier", "modifiers", "function_declarator", "parameters", "parameter_list",
    "formal_parameters", "parameter", "formal_parameter", "required_parameter",
    "typed_parameter", "parameter_declaration", "type_annotation", "mutable_specifier",
    "block", "statement_block", "compound_statement", "statement_list", "expression_statement",
    "if_expression", "if_statement", "elif_clause", "else_clause", "while_statement",
    "while_expression", "for_statement", "break_statement", "break_expression",
    "continue_statement", "continue_expression", "return_statement", "return_expression",
    "pass_statement", "empty_statement", "local_variable_declaration", "lexical_declaration",
    "variable_declarator", "declaration", "init_declarator", "var_declaration", "var_spec",
    "short_var_declaration", "let_declaration", "assignment", "assignment_expression",
    "assignment_statement", "augmented_assignment", "augmented_assignment_expression",
    "compound_assignment_expr", "update_expression", "inc_statement", "dec_statement",
}
_BOTH = _Expression("boolean", _BOOLEAN)


class _Plan(NamedTuple):
    """Unit-owned, selection-independent facts. No Inspector or answer is retained."""
    owner: Node
    lang: str
    writes: dict
    reachable: frozenset[int]
    remaining: int


def _scope(flow, file, node, unit):
    _require(isinstance(node, Node) and node.type == "identifier" and type(file) is str
             and 0 < len(file) <= 512, "expected one direct local destination")
    _require(isinstance(getattr(unit, "node", None), Node), "missing function unit")
    ev = flow.ev
    root = ev.root_of(file)
    lang, owner = unit.lang, unit.node
    _require(root and not root.has_error and not ev.source_error(file)
             and ev.language_of(file) == lang and owner.type == _OWNERS.get(lang),
             "expected an ordinary function")
    _require(len(ev._data[file]) <= 16_384 and owner.descendant_count <= 4096, _LIMIT)
    _require(ev.exact_node(file, *node.byte_range) == node and ev.exact_node(file, *owner.byte_range) == owner,
             "selection outside source snapshot")
    plan = getattr(unit, "_local_use_plan", None)
    if plan is not None:
        _require(plan.owner == owner and plan.lang == lang, "inconsistent function identity")
        return plan
    _require(not any(t.type == "async" for t in owner.children), "expected a synchronous function")
    top = children(root)
    if lang == "java":
        _require(len(top) == 1 and top[0].type == "class_declaration"
                 and owner.parent == top[0].child_by_field_name("body"), "expected a direct Java method")
    elif lang == "go":
        _require(len(top) == 2 and top[0].type == "package_clause" and top[1] == owner,
                 "expected one standalone Go function")
    else:
        _require(top == [owner], "expected one standalone function")
    if lang in {"c", "cpp"}:
        _require(b"\\" not in ev._data[file] and b"??" not in ev._data[file],
                 "unsupported source translation")
    pending = [(child, 1) for child in children(owner)]
    while pending:
        item, depth = pending.pop()
        kind = item.type
        _require(depth <= 64, _LIMIT)
        _require(kind in _SYNTAX, "unsupported operation, binding or control")
        if lang == "c":
            _require(kind not in _TRUTH and not (kind == "primitive_type" and item.text == b"bool"),
                     "C Boolean spelling requires a dialect or macro context")
        if kind in _TYPES:
            _require(item.text in _TYPES[kind] and (kind != "type_identifier" or lang == "go")
                     and (kind != "type" or item.text != b"None" or item.parent == owner),
                     "expected a plain scalar type")
        elif kind == "identifier":
            _require(re.fullmatch(rb"[a-zA-Z_$][a-zA-Z_$0-9]{0,63}", item.text),
                     "unsupported identifier spelling")
            if lang == "go":
                _require(item.text not in {b"_", b"int", b"bool", b"true", b"false"},
                         "discard or shadowed Go predeclared name")
            if lang in _ECMA:
                _require(item.text not in {b"arguments", b"eval"}, "dynamic parameter or scope access")
        elif kind == "modifiers":
            _require(item.parent == owner and all(t.type in {"static", "private", "public", "protected", "final"}
                                                  for t in parts(item)), "unsupported modifiers")
        elif kind == "required_parameter":
            _require(not item.child_by_field_name("value"), "default parameter")
        elif kind == "assignment":
            _require(not item.child_by_field_name("type"), "annotated assignment")
        elif kind == "for_statement":
            _require(lang == "go" and len(children(item)) == 2, "expected a simple loop condition")
        pending.extend((part, depth + 1) for part in children(item))
    if lang == "java":
        # The common IR permits nested same-spelling bindings. A Java
        # parameter or local still in scope prohibits that redeclaration.
        _require(not ScopedBindings(owner, lang).issues, "ambiguous Java local scope")


def _literal(node):
    if node.type in _TRUTH:
        _require(node.text in {b"true", b"false", b"True", b"False"})
        truth = node.text in {b"true", b"True"}
    else:
        _require(node.type in _NUMBERS and re.fullmatch(rb"0|[1-9][0-9]{0,4}", node.text)
                 and int(node.text) <= 32767, "expected a small decimal or Boolean")
        truth = node.text != b"0"
    return _Expression("boolean", frozenset((truth,)))


class _Paths(_Query):
    """Use the Java residual walk with a strict, language-neutral scalar transfer."""

    def __init__(self, file, node, unit, plan):
        self.file, self.lang = file, unit.lang
        index = unit.read_obligations
        _require(not index.reasons and index.ir.graph is unit.cfg, "incomplete local bindings or instructions")
        self.ir, self.reaching, self.uses = index.ir, index.reaching, index.uses
        self.writes = plan.writes if plan else {
            (row["block"], name): row for row, name in
            zip(self.reaching.defs, self.reaching.def_nodes, strict=True)
        }
        matches = [row for (_, name), row in self.writes.items() if name == node]
        self.slot = self.ir.bindings.declaration(node)
        _require(len(matches) == 1 and matches[0]["kind"] in {"assignment", "update"}
                 and matches[0]["reachable"] and self.slot is not None and self.slot not in self.ir.params,
                 "expected a reachable initialized local write")
        self.definition = matches[0]
        self.correlated = False
        if plan is None:
            self.work = _WORK
            self.observing = False
            reachable = self._validate()
            plan = _Plan(unit.node, unit.lang, self.writes, reachable, self.work)
            unit._local_use_plan = plan
        _require(self.definition["block"] in plan.reachable, "no structural entry to selected write")
        # Reuse never changes the logical allowance for the residual walk.
        self.work = plan.remaining
        self.observing = True

    def _validate(self):
        # Check every instruction, including unobserved effects, and require
        # entry reachability with the same literal gates as the residual walk.
        graph = {}
        for b, code in enumerate(self.ir.code):
            truth = None
            for ins in code:
                effect = self._instruction(b, ins)
                if ins.action.kind == "test":
                    truth = effect.unread
            graph[b] = self._edges(b, truth) if b != 1 else []
        seen, pending = set(), [0]
        while pending:
            self._charge()
            block = pending.pop()
            if block not in seen:
                seen.add(block)
                pending.extend(graph[block])
        return frozenset(seen)

    def _name(self, node):
        use = self.uses.get((self.block, node))
        _require(use and not use["mayBeUnassigned"] and use["definitions"],
                 "unresolved or possibly uninitialized read")
        self.seen.append(node)
        if self.observing and use["slot"] == self.definition["slot"]:
            return _Expression("boolean", _EMPTY, frozenset((use["id"],)))
        return _BOTH

    def _expr(self, node):
        # Truth is needed only on continuations with no selected read yet.
        # Keep no numeric value or correlation across independent tests.
        self._charge()
        kind = node.type
        if kind == "identifier":
            return self._name(node)
        if kind in _GROUP:
            items = children(node)
            _require(len(items) == 1, "unsupported grouping")
            return self._expr(items[0])
        if kind in _UNARY:
            items = parts(node)
            _require(len(items) == 2 and items[0].type in {"!", "not"}, "unsupported unary operation")
            value = self._expr(items[1])
            return _Expression("boolean", frozenset(not v for v in value.unread), value.first)
        if kind in _BINARY:
            items = parts(node)
            _require(len(items) == 3, "unsupported comparison chain")
            op = items[1].type
            left, right = self._expr(items[0]), self._expr(items[2])
            if op in {"and", "or", "&&", "||"}:
                return _binary({"and": "&&", "or": "||"}.get(op, op), left, right)
            _require(op in {"==", "!=", "===", "!==", ">", "<", ">=", "<="}
                     or op in {"+", "-"} and self.lang not in _NATIVE,
                     "unsupported or potentially abrupt scalar operation")
            _require(self.lang not in {"c", "cpp", "go"} or not (left.first and right.first),
                     "unspecified relative order of two possible reads")
            first = left.first | (right.first if left.unread else _EMPTY)
            return _Expression("boolean", _BOOLEAN if left.unread and right.unread else _EMPTY, first)
        if kind in _CHOICE:
            arms = children(node)
            _require(len(arms) == 3, "expected two complete arms")
            if self.lang == "python":
                arms[0], arms[1] = arms[1], arms[0]
            return _choice(*(self._expr(arm) for arm in arms))
        return _literal(node)

    def _assignment(self, ins):
        a, slot = ins.action, ins.slot
        _require(slot is not None and slot not in self.ir.params and a.target.type == "identifier"
                 and self.ir.bindings.declaration(a.target) == slot, "expected a direct local store")
        if self.lang in _ECMA:
            decl = slot.parent.parent
            keyword = decl.child_by_field_name("kind")
            _require(decl.type == "lexical_declaration" and keyword
                     and (slot == a.target or keyword.type == "let" and slot.start_byte < a.target.start_byte),
                     "unsupported or invalid lexical write")
        if self.lang == "rust" and a.target != slot:
            _require(any(c.type == "mutable_specifier" for c in children(slot.parent)),
                     "expected mutable Rust storage")
        if not a.compound:
            _require(a.value is not None, "expected initialized local")
            return self._expr(a.value)
        _require(self.lang not in _NATIVE, "unproved native update")
        previous = self._name(a.target)
        if a.value is None:
            _require(_outer(a.target).type in {"update_expression", "inc_statement", "dec_statement"})
            return previous
        op = _outer(a.target).child_by_field_name("operator")
        _require(op and op.type in {"+=", "-="}, "unsupported compound operation")
        rhs = self._expr(a.value)
        _require(self.lang != "go" or not (previous.first and rhs.first), "uncertain update order")
        return _Expression("boolean", _BOOLEAN if previous.unread and rhs.unread else _EMPTY,
                           previous.first | (rhs.first if previous.unread else _EMPTY))

    def _instruction(self, block, ins):
        self._charge()
        self.block, self.seen = block, []
        a = ins.action
        _require(not ins.conditional and a.kind in {"bind", "invalidate", "return", "expr", "test"},
                 "unsupported local instruction")
        if a.kind in {"bind", "invalidate"}:
            result = self._assignment(ins)
        else:
            _require(a.value or a.kind == "return", "missing expression")
            result = self._expr(a.value) if a.value else _BOTH
        # Python's condition can precede an earlier byte in evaluation order.
        _require(len(self.seen) == len(ins.reads) and set(self.seen) == set(ins.reads),
                 "unaccounted local access")
        return result

    def describe(self, node):
        answer = self.run(node)
        # The Java query reserves a mixed answer for refinement. Here the
        # contract asks explicitly for both kinds of structural path.
        if answer["firstUses"] and answer["stops"]:
            answer.update(status="may", complete=True, reasons=[])
        _require(answer["complete"], "incomplete first-read traversal")
        answer["declaration"] = dict(file=self.file, slot=self.definition["slot"], **position(self.slot))
        for stop in answer["stops"]:
            if stop["kind"] == "overwrite":
                index = stop["definition"]
                stop.update(file=self.file, slot=self.definition["slot"], **position(self.reaching.def_nodes[index]))
        answer["firstUses"].sort(key=lambda r: r["byteOffset"]["start"])
        answer["assumptions"] = [
            "otherwise well-formed source with built-in scalar inputs and operations",
            "selected write completed, direct local reads on structural paths",
            "nonliteral decisions independent, including repeated tests",
        ]
        if self.lang in _ECMA:
            answer["assumptions"].append("primitive Number or Boolean inputs, no scope hooks")
        elif self.lang == "python":
            answer["assumptions"].append("exact built-in int or bool inputs, no conversion or scope hooks")
        elif self.lang in {"c", "cpp"}:
            answer["assumptions"].append("standalone scalar source without external preprocessing")
        return answer


def describe(flow, file, node, unit):
    """Select the exact destination identifier of an ordinary initialized local write."""
    try:
        plan = _scope(flow, file, node, unit)
        return _Paths(file, node, unit, plan).describe(node)
    except _Unknown as exc:
        return dict(kind="local-write-uses", status="unknown", complete=False, reasons=[str(exc)],
                    assumptions=[], declaration=None, definition=None, firstUses=[], stops=[])
