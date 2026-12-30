"""First reads of one completed store, with same-slot alternatives at each join.

The continuation starts after the selected value was stored. The reaching
candidates at each read are instead relative to function entry, so a read
may be mandatory after this store and still have several incoming definitions.
"""
from __future__ import annotations

from typing import NamedTuple

from tree_sitter import Node

from .local_uses import _BOTH, _ECMA, _Paths, _scope
from .model import children
from .read_obligations import _outer
from .uses import _EVIDENCE, _WORK, _Unknown, _location, _require


class _Index(NamedTuple):
    """A private unit cache. Never put relaxed checks into the local_uses plan."""
    owner: Node
    lang: str
    by_name: dict
    writes: dict
    parameters: frozenset[Node]
    reachable: frozenset[int]
    remaining: int


def _lookup(flow, file, node, unit):
    _require(getattr(flow, "ev", None) is not None and type(getattr(unit, "lang", None)) is str,
             "missing local analysis context")
    plan = getattr(unit, "_local_slots_index", None)
    if plan is None:
        _scope(flow, file, node, unit)
        if unit.lang == "go":
            result = unit.node.child_by_field_name("result")
            _require(not result or result.type != "parameter_list"
                     or not any(p.children_by_field_name("name") for p in children(result)),
                     "implicit Go results are unsupported")
        return None
    # The scalar grammar, budgets and source shape were checked for this
    # immutable owner. Check both identities again even for warm selections.
    _require(isinstance(node, Node) and node.type == "identifier" and type(file) is str
             and 0 < len(file) <= 512 and unit.node == plan.owner and unit.lang == plan.lang
             and flow.ev.language_of(file) == unit.lang
             and flow.ev.exact_node(file, *node.byte_range) == node
             and flow.ev.exact_node(file, *unit.node.byte_range) == unit.node,
             "selection outside validated source snapshot")
    return plan


class _SlotPaths(_Paths):
    """Same scalar expression transfer, entry checks and residual DFS as local_uses."""

    def __init__(self, file, node, unit, plan):
        self.file, self.lang = file, unit.lang
        facts = unit.read_obligations
        _require(not facts.reasons and facts.ir.graph is unit.cfg, "incomplete direct local control or binding")
        self.ir, self.reaching, self.uses = facts.ir, facts.reaching, facts.uses
        if plan is None:
            by_name = dict(zip(self.reaching.def_nodes, self.reaching.defs, strict=True))
            _require(len(by_name) == len(self.reaching.defs), "ambiguous definition occurrence")
            self.writes = {(d["block"], n): d for n, d in by_name.items()}
            self.parameters = frozenset(self.ir.params)
        else:
            by_name, self.writes, self.parameters = plan.by_name, plan.writes, plan.parameters
        self.definition = by_name.get(node)
        self.slot = self.ir.bindings.declaration(node)
        _require(self.definition and self.definition["kind"] in {"assignment", "update"}
                 and self.definition["reachable"] and self.slot in by_name
                 and self.definition["slot"] == self.ir.slots[self.slot],
                 "expected a reachable explicit local store")
        self.blank = by_name[self.slot]["kind"] == "uninitialized"
        self.correlated = False
        if plan is None:
            self.work, self.observing = _WORK, False
            reachable = self._validate()
            plan = _Index(unit.node, unit.lang, by_name, self.writes, self.parameters, reachable, self.work)
            unit._local_slots_index = plan
        _require(self.definition["block"] in plan.reachable, "no structural entry to selected write")
        self.work, self.observing = plan.remaining, True

    def _assignment(self, ins):
        a, slot = ins.action, ins.slot
        if slot in self.parameters:
            # A formal's entry definition is a possible predecessor, never
            # the explicit write selected here. Exclude implicit updates.
            _require(a.kind == "bind" and not a.compound and a.value is not None
                     and a.target.type == "identifier" and a.target != slot
                     and self.ir.bindings.declaration(a.target) == slot
                     and _outer(a.target).type in {"assignment", "assignment_expression", "assignment_statement"},
                     "expected a plain parameter assignment")
            if self.lang == "rust":
                _require(any(c.type == "mutable_specifier" for c in children(slot.parent)),
                         "expected mutable parameter storage")
            return self._expr(a.value)
        if not a.compound and a.value is None:
            # A declaration is a kill in the existing may-reaching graph.
            # It supplies no explicit value here. _name checks every read
            # against the graph's unassigned sentinel, even before selection.
            _require(a.kind == "bind" and slot is not None and a.target == slot
                     and slot.parent.type in {"variable_declarator", "declaration", "var_spec", "let_declaration"},
                     "unsupported blank declaration")
            if self.lang in _ECMA:
                keyword = slot.parent.parent.child_by_field_name("kind")
                _require(keyword and keyword.type == "let", "expected a mutable lexical declaration")
            return _BOTH
        return super()._assignment(ins)

    def describe(self, node):
        report = super().describe(node)
        for stop in report["stops"]:
            if stop["kind"] == "overwrite":
                other = self.reaching.defs[stop["definition"]]
                _require(other["kind"] in {"assignment", "update"},
                         "scope restart without an explicit overwrite")
        remaining = _EVIDENCE
        for use in report["firstUses"]:
            ids = self.reaching.uses[use["id"]]["definitions"]
            remaining -= len(ids)
            _require(remaining >= 0, "incoming definition limit exceeded")
            self._charge(len(ids))
            incoming = []
            for index in ids:
                row = self.reaching.defs[index]
                _require(row["reachable"] and row["kind"] in {"assignment", "update", "parameter"}
                         and row["slot"] == use["slot"] and use["id"] in row["uses"],
                         "missing explicit same-slot reaching evidence")
                incoming.append(dict(_location(self.file, row), kind=row["kind"]))
            use["reachingDefinitions"] = sorted(incoming, key=lambda d: d["byteOffset"]["start"])
        report["bindingKind"] = "parameter" if self.slot in self.parameters else "local"
        report["declaration"]["withoutInitializer"] = self.blank
        report["assumptions"].append("incoming definitions from entry use the unrefined statement graph")
        return report


def describe(flow, file, node, unit):
    """Select an exact identifier written by a direct scalar assignment or update."""
    try:
        plan = _lookup(flow, file, node, unit)
        return _SlotPaths(file, node, unit, plan).describe(node)
    except _Unknown as exc:
        return dict(kind="local-write-uses", status="unknown", complete=False, reasons=[str(exc)],
                    assumptions=[], declaration=None, definition=None, bindingKind=None, firstUses=[], stops=[])
