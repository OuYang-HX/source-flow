"""Local Java identifier occurrences in traditional switches and exception handlers.

This optional query extends lexical indexing only. It deliberately does not
turn occurrence counts into reachability, dominance or initialization proofs.
"""
from __future__ import annotations

from .bindings import Bindings

_SWITCH = {"switch_expression", "switch_block"}


class ScopedBindings(Bindings):
    _scopes = Bindings._scopes | _SWITCH

    def __init__(self, unit, lang, **options):
        super().__init__(unit, lang, **options)
        if lang != "java" or unit.type not in {"method_declaration", "constructor_declaration"} or self.body == unit:
            self._issues.add("requires an ordinary Java method or constructor body")
        if not self._issues:
            # The grammar alone accepts overlapping formal, handler and
            # local declarations that Java forbids. Ignore disjoint peers.
            for (_, name), sym in self._symbols.items():
                outer = self._parent.get(sym.scope)
                while outer is not None:
                    prev = self._symbols.get((outer, name))
                    if prev and prev.visible <= sym.declaration.start_byte:
                        self._issues.add("overlapping local declarations")
                        return
                    outer = self._parent.get(outer)

    def _statement(self, node, scope):
        kind = node.type
        if kind in _SWITCH:
            # Colon-delimited statement groups share a block. An entry
            # through a later label can bypass an earlier initializer.
            return
        if kind == "catch_clause":
            body = node.child_by_field_name("body")
            formal = next((n for n in node.named_children if n.type == "catch_formal_parameter"), None)
            name = formal and formal.child_by_field_name("name")
            if not (name and body and body.type == "block"):
                self._issues.add("unsupported exception parameter")
                return
            self._declare(name, body)
            return
        if (kind in {"switch_rule", "guard", "pattern", "method_reference", "record_declaration",
                     "annotation", "marker_annotation"} or kind.endswith("_pattern")):
            self._issues.add("unsupported scoped declaration or name")
            return
        super()._statement(node, scope)

    @staticmethod
    def _nonlocal_name(node):
        # A statement label is in a distinct namespace.
        return (node.parent.type in {"continue_statement", "break_statement", "labeled_statement"}
                or Bindings._nonlocal_name(node))

    def describe(self, node):
        if node.type != "identifier":
            return dict(complete=False, reasons=["requires one local Java identifier"], symbols=[])
        result = super().describe(node)
        if not result["complete"]:
            result["symbols"] = []
        return result


def describe(unit, node):
    if unit.lang != "java":
        return dict(complete=False, reasons=["requires Java lexical scope"], symbols=[])
    if not hasattr(unit, "_scoped"):
        unit._scoped = ScopedBindings(unit.node, unit.lang)
    return unit._scoped.describe(node)
