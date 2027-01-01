"""Control dependencies of the writes supplying a selected local read."""
from .argument_dependency import _Entry
from .decision_errors import Exhausted, Unsupported
from .dominance import dominance
from .guards import _strip
from .predicates import parts

_BINARY = {"==", "!=", "===", "!==", ">", ">=", "<", "<=", "&&", "||", "and", "or"}
_UNARY = {"!", "not"}


def _controls(ir):
    if any(b["kind"] not in {"entry", "exit", "statement", "branch", "return"} for b in ir.blocks):
        raise Unsupported("expected ordinary branching assignments")
    result = dominance(dict(complete=True, blocks=ir.blocks, edges=ir.edges))
    if not result["complete"]:
        raise Exhausted("control dependency budget exceeded")
    if False in result["canReachExit"]:
        raise Unsupported("nonterminating region in definition graph")
    parents = [set() for _ in ir.blocks]
    for edge in result["controlDependencies"]:
        parents[edge["to"]].add(edge["from"])
    return parents


class Conditional(_Entry):
    """Attach predicates only when a value has alternative definitions."""

    def guards(self, read):
        ir = self.unit.ir
        if ir not in self.controls:
            self.spend(len(ir.blocks) + len(ir.edges))
            self.controls[ir] = _controls(ir)
        parents = self.controls[ir]
        reaching = self.unit.reaching
        use = reaching.uses[self.local.index[read][0]]
        work = [reaching.defs[k]["block"] for k in use["definitions"]]
        # A write may be controlled by an inner branch which is itself
        # conditional. Include transitive parents, sharing common ancestors.
        controllers = set()
        while work:
            block = work.pop()
            self.spend(1 + len(parents[block]))
            for parent in parents[block]:
                if parent not in controllers:
                    controllers.add(parent)
                    work.append(parent)
        if not controllers:
            raise Unsupported("no controlling predicate for alternative definitions")
        for block in sorted(controllers):
            code = ir.code[block]
            if len(code) != 1 or code[0].action.kind != "test" or not code[0].action.value:
                raise Unsupported("unverified controlling predicate")
            yield _strip(code[0].action.value)

    def children(self, node, row):
        if node.type in {"binary_expression", "comparison_operator", "boolean_operator",
                         "unary_expression", "not_operator"}:
            if node.child_count > 16:
                raise Exhausted("predicate operand limit exceeded")
            items = parts(node)
            if len(items) == 3 and items[1].type in _BINARY:
                row.update(operator=items[1].type)
                return "predicate", [(items[0], None), (items[2], None)]
            if len(items) == 2 and items[0].type in _UNARY:
                row.update(operator=items[0].type)
                return "predicate", [(items[1], None)]
        kind, refs = super().children(node, row)
        if kind == "alternatives":
            condition = node.child_by_field_name("condition")
            if self.unit.lang == "python":
                condition = parts(node)[2]
            if condition is None:
                raise Unsupported("expected a condition for both expression arms")
            tests = [_strip(condition)]
        elif kind == "read" and len(refs) > 1:
            tests = list(self.guards(node))
        else:
            return kind, refs
        row.update(valueCount=len(refs))
        return "guarded-values", [*refs, *((test, None) for test in tests)]
