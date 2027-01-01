"""Lazily lower one syntax unit into ordered, source-backed operations per CFG block.

Slots are declaration nodes, so reusing a name in an inner scope does not create
a data-flow edge. The IR retains the original expression tree for cheap queries.
"""
from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass
from functools import cached_property

from tree_sitter import Node

from . import object_syntax as syntax
from .bindings import Bindings, _UPDATES, _WRITES
from .object_syntax import Action, unwrap
from .structure import position

_NATIVE = {"c", "cpp", "rust"}
_MARKERS = {"entry", "exit", "break", "continue", "catch", "finally", "default",
            "fallthrough", "dispatch", "exception", "resume"}
_GUARDS = {"branch", "loop", "switch", "case"}
_SWITCH = {"switch_expression", "switch_statement", "switch_block", "expression_switch_statement"}
_EXTENDED_CONTROL = {"unsupported control: " + kind for kind in _SWITCH | {"try_statement"}}
_EFFECTS = _WRITES | _UPDATES | {"short_var_declaration", "named_expression"}
_NAMES = {"identifier", "shorthand_property_identifier", "shorthand_field_identifier"}
_UNKNOWN = (Action("unknown"),)


def contains(outer: Node, inner: Node) -> bool:
    return outer.start_byte <= inner.start_byte and inner.end_byte <= outer.end_byte


def _parts(node):
    return [n for n in node.named_children if not n.is_extra]


def _side_effect(node):
    # Include the root: a guard can be an assignment or update in its own right.
    stack = [node]
    while stack:
        expr = stack.pop()
        if expr.type in _EFFECTS:
            return True
        if expr.type == "unary_expression":
            operator = expr.child_by_field_name("operator")
            if operator is not None and operator.type == "delete":
                return True
        if expr.named_child_count:
            stack.extend(expr.named_children)
    return False


def _conditional_write(node):
    if node.type == "expression_statement":
        node = node.named_child(0)
    if node is None:
        return False
    op = unwrap(node).child_by_field_name("operator")
    return op is not None and op.type in {"&&=", "||=", "??="}


def _native(node):
    if node.type in {"expression_statement", "init_statement"}:
        parts = _parts(node)
        if len(parts) != 1:
            return _UNKNOWN
        node = parts[0]
    if syntax._unsupported_write(node):
        return _UNKNOWN
    if node.type in {"let_declaration", "const_item"}:
        target = node.child_by_field_name("pattern") or node.child_by_field_name("name")
        if not target or target.type != "identifier" or node.child_by_field_name("alternative"):
            return _UNKNOWN
        return (Action("bind", target, node.child_by_field_name("value")),)
    if node.type == "declaration":
        result = []
        for decl in node.children_by_field_name("declarator"):
            target = decl.child_by_field_name("declarator") if decl.type == "init_declarator" else decl
            if not target or target.type != "identifier":
                return _UNKNOWN
            result.append(Action("bind", target, decl.child_by_field_name("value")))
        return tuple(result) or _UNKNOWN
    if node.type in {"return_statement", "return_expression"}:
        children = _parts(node)
        return (Action("return", value=children[0] if children else None),)
    if node.type in {"assignment_expression", "compound_assignment_expr", "update_expression"}:
        left = node.child_by_field_name("left") or node.child_by_field_name("argument")
        op = node.child_by_field_name("operator")
        compound = node.type != "assignment_expression" or op and op.type != "="
        if left is None or unwrap(left).type != "identifier":
            return _UNKNOWN
        return (Action("invalidate" if compound else "bind", unwrap(left),
                       node.child_by_field_name("right"), bool(compound)),)
    if node.type.endswith(("_statement", "_declaration")):
        return _UNKNOWN
    return (Action("expr", value=node),)


def _lower(node, lang, kind, owner):
    if kind in _MARKERS or node.is_extra or node.type in {"empty_statement", ";"}:
        return ()
    if node.has_error:
        return _UNKNOWN
    # The C and C++ grammars also use expression_statement for a
    # standalone semicolon. Only accept the exact empty syntax here.
    if (lang in {"c", "cpp"} and node.type == "expression_statement"
            and node.child_count == 1 and node.children[0].type == ";"):
        return ()
    if node.descendant_count > 2048:
        owner.exhausted = True
        return _UNKNOWN
    if kind == "bind":
        targets = _parts(node) if lang == "go" and node.type == "expression_list" else [unwrap(node)]
        if not targets or any(name.type != "identifier" for name in targets):
            return _UNKNOWN
        return tuple(Action("iterate", n) for n in targets if lang != "go" or n.text != b"_")
    if kind == "throw":
        parts = _parts(node)
        if len(parts) > 1 or parts and _side_effect(parts[0]):
            return _UNKNOWN
        return (Action("throw", value=parts[0] if parts else None),)
    if kind in _GUARDS:
        return _UNKNOWN if _side_effect(node) else (Action("test", value=node),)
    if lang in _NATIVE:
        return _native(node)
    return syntax.statement(node, lang)


def _region(action, node):
    if action.target is None:
        return action.value or node
    if action.kind in {"catch", "iterate"}:
        return action.target
    if node.type in {"declaration", "init_statement", "local_variable_declaration", "lexical_declaration",
                     "variable_declaration", "var_declaration", "const_declaration"}:
        parent = action.target.parent
        if parent and parent.type == "array_declarator":
            parent = parent.parent
        if parent and parent.type in {"init_declarator", "variable_declarator", "var_spec", "const_spec"}:
            return parent
        return action.target
    return node


def _only_go_allocations(root):
    # A fresh &T{...} does not expose the storage of any existing binding.
    pending = [root]
    found = False
    while pending:
        n = pending.pop()
        if n.type == "unary_expression" and (op := n.child_by_field_name("operator")):
            if op.type == "&":
                if not syntax.fresh(n, "go"):
                    return False
                found = True
            elif op.type == "*":
                return False
        pending.extend(n.named_children)
    return found


def _handler_name(clause):
    target = clause.child_by_field_name("parameter")
    if target is not None:
        return target
    for child in clause.named_children:
        if child.type == "catch_formal_parameter":
            return child.child_by_field_name("name")
        if child.type == "parameter_list":
            return next((p.child_by_field_name("declarator") for p in child.named_children
                         if p.type == "parameter_declaration"), None)
        if child.type == "as_pattern":
            alias = child.child_by_field_name("alias")
            return alias.named_child(0) if alias else None
    return None


class _StructuredBindings(Bindings):
    """Extra lexical scopes needed only for the opt-in statement graph."""
    _scopes = Bindings._scopes | _SWITCH | {"switch_body", "expression_case", "default_case"}

    def __init__(self, unit, lang):
        self.handlers = {}
        super().__init__(unit, lang)
        if lang == "python":
            # An except alias is deleted on every exit. It is safe to treat
            # as an ordinary definition only when confined to this handler.
            for clause, target in self.handlers.items():
                symbol = self._refs.get(target)
                if (symbol is None or symbol.declaration != target
                        or any(not contains(clause, n) for n in symbol.reads + symbol.writes)):
                    self._issues.add("handler binding escapes clause")

    def _statement(self, node, scope):
        if node.type in _SWITCH:
            return
        if node.type in {"catch_clause", "except_clause"}:
            target = _handler_name(node)
            if target is not None:
                self.handlers[node] = target
                self._declare(target, scope, node, iteration=target)
            return
        super()._statement(node, scope)


@dataclass(frozen=True, slots=True)
class Instruction:
    action: Action
    slot: Node | None
    reads: tuple[Node, ...]
    region: Node
    conditional: bool = False


class Instructions:
    """The same lowering feeds reaching definitions, constraints and scalar state."""

    def __init__(self, unit, *, embedded=None):
        self.node, self.lang = unit.node, unit.lang
        self.graph = unit.cfg
        layout = self.graph.describe(unit.node, handles_choices=True)
        if _EXTENDED_CONTROL.intersection(layout["reasons"]):
            self.graph = unit.deep_cfg
            layout = self.graph.describe(unit.node, handles_choices=True)
        self.nodes = self.graph.block_nodes()
        self.blocks = layout["blocks"]
        self.edges = layout["edges"]
        self.succ = [[] for _ in self.blocks]
        for edge in self.edges:
            self.succ[edge["from"]].append((edge["to"], edge["kind"]))
        if self.graph is unit.cfg:
            self.bindings = unit.bindings
        else:
            self.bindings = _StructuredBindings(unit.node, unit.lang)
        self.exhausted = self.graph.exhausted or self.bindings.exhausted
        problems = set(self.bindings.issues) | set(layout["reasons"])
        if unit.lang == "go" and problems == {"possible alias"} and _only_go_allocations(unit.node):
            problems.clear()
        self.slots = {}
        self.params = []
        reads, writes = [], set()
        for decl, kind, uses, defs in self.bindings.references():
            self.slots[decl] = len(self.slots)
            if kind == "parameter":
                self.params.append(decl)
            reads.extend(uses)
            writes.update(defs)
        if len(self.slots) > 128 or len(reads) + len(writes) > 1024:
            self.exhausted = True
            problems.add("instruction unit limit exceeded")
        self.code = [[] for _ in self.blocks]
        if not problems:
            reads.sort(key=lambda n: n.start_byte)
            offsets = [n.start_byte for n in reads]
            covered = set()
            count = 0
            for i, node in enumerate(self.nodes):
                kind = self.blocks[i]["kind"]
                if kind == "catch":
                    target = self.bindings.handlers.get(node.parent)
                    actions = (Action("catch", target),) if target is not None else ()
                else:
                    actions = _lower(node, unit.lang, kind, self)
                    if embedded is not None and actions == _UNKNOWN and self.graph is unit.cfg:
                        # Only the specialized interpreter understands nested
                        # writes. Require explicit accounting for every target.
                        extra = embedded(node, kind, self.bindings)
                        if extra is not None:
                            actions, nested = extra
                            writes.difference_update(nested)
                for action in actions:
                    if action.kind == "unknown":
                        problems.add("unsupported instruction: " + node.type)
                        continue
                    target = action.target
                    slot = self.bindings.declaration(target) if target and target.type in _NAMES else None
                    if target and action.kind != "store":
                        if slot is None:
                            problems.add("non-local or unbound write")
                        else:
                            writes.discard(target)
                    region = _region(action, node)
                    if kind != "catch" and not contains(node, region):
                        region = node
                    lo, hi = bisect_left(offsets, region.start_byte), bisect_left(offsets, region.end_byte)
                    access = tuple(reads[lo:hi])
                    covered.update(access)
                    count += 1 + len(access)
                    if count > 2048:
                        self.exhausted = True
                        problems.add("instruction expansion limit exceeded")
                        break
                    conditional = action.compound and _conditional_write(node)
                    self.code[i].append(Instruction(action, slot, access, region, conditional))
                if count > 2048:
                    break
            if writes:
                problems.add("unmodeled write")
            if covered != set(reads):
                problems.add("unmodeled read")
        self.reasons = sorted(problems)

    def selected(self, node):
        layout = self.graph.describe(node, handles_choices=True)
        first = layout["selectedBlock"]
        return layout.get("selectedBlocks") or ([first] if first is not None else [])

    @cached_property
    def _report(self):
        if self.reasons:
            return dict(complete=False, reasons=self.reasons, instructions=[], edges=[], slots=[])
        rows = []
        for i, instructions in enumerate(self.code):
            for ins in instructions:
                item = dict(block=i, op=ins.action.kind, **position(ins.region))
                if ins.slot is not None:
                    item["slot"] = self.slots[ins.slot]
                if ins.conditional:
                    item["conditional"] = True
                if ins.action.value is not None:
                    item["expression"] = position(ins.action.value)
                item["reads"] = [self.slots[self.bindings.declaration(n)] for n in ins.reads]
                rows.append(item)
        return dict(complete=True, reasons=[], instructions=rows, edges=self.edges,
                    slots=[position(d) for d in self.slots])

    def describe(self, node):
        return dict(self._report, selectedBlocks=self.selected(node))
