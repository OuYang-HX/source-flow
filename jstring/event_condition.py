"""Compare protocol membership with a selected ordinary if on every finite visit."""
from .arguments import _at
from .event_order import _Unknown
from .event_protocol import _anchors, _validate
from .guarded_events import _check, _program, _routes
from .model import children
from .structure import position


def _target(file, node, graph, owners):
    block = graph["selectedBlock"]
    _check(node.type in {"if_statement", "if_expression"} and block is not None
           and graph["blocks"][block]["kind"] == "branch"
           and owners[block] == node.child_by_field_name("condition"),
           "expected a complete if with its own decision block")
    return dict(file=file, block=block, **position(node))


def unknown(reason):
    return dict(kind="guarded-events", comparison="condition", complete=False, status="unknown",
                phase="unknown", assumptions=[], reasons=[reason], before=[], after=[], states=[],
                target=None, conditionSite=None, parameters=[], inputCount=None, reachedInputs=None,
                events=[], witnesses=[])


def describe(flow, file, node, unit, *, contract, boolean_inputs=False, boolean_locals=False):
    try:
        # The guarded compiler checks every branch and loop, including unreachable ones.
        _validate(flow, file, node, unit, contract, literal_returns=True,
                  defer_rust_conditions=True, defer_rust_locals=boolean_locals)
        _check(contract.phase == "before" and type(boolean_inputs) is bool and type(boolean_locals) is bool,
               "expected a before-condition observation")
        graph, target, sites = _anchors(file, node, unit, contract, locate_target=_target)
        owners = unit.cfg.block_nodes()
        for site in sites:
            owner = owners[site["block"]]
            _check(owner.type == "expression_statement" and len(children(owner)) == 1
                   and children(owner)[0].type in {"call", "call_expression", "method_invocation"},
                   "expected a standalone marker call")
        slots, edges, assumptions = _program(flow, file, unit, graph, boolean_inputs, boolean_locals,
                                            "_event_condition_cache")
        block = target["block"]
        # Compilation preserves the order of outgoing edges, including parallel edges.
        labels = [edge["kind"] for edge in graph["edges"] if edge["from"] == block]
        true_mask = edges[block][labels.index("true")][1]
        table = {site["block"]: row for site, row in zip(sites, contract.transitions, strict=True)}
        witnesses, reached = _routes(edges, len(slots), block, table, contract.initial, true_mask=true_mask)
    except _Unknown as exc:
        return unknown(str(exc))
    for w in witnesses:
        w["matches"] = (w["before"] in contract.allowed) == w["condition"]
    outcomes = {w["matches"] for w in witnesses}
    status = ("unreachable" if not outcomes else "mixed" if len(outcomes) == 2
              else "all" if True in outcomes else "none")
    states = sorted({w["before"] for w in witnesses})
    return dict(kind="guarded-events", comparison="condition", complete=True, status=status, phase="before",
                assumptions=list(assumptions), reasons=[], before=states, after=list(states),
                states=list(states), target=target, conditionSite=dict(file=file, block=block, **position(owners[block])),
                parameters=[_at(file, p) for p in slots], inputCount=1 << len(slots),
                reachedInputs=reached, events=sites, witnesses=witnesses)
