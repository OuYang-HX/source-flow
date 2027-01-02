"""Compare two symbolic array positions at an observation or selected subtraction."""
from .decision_errors import Exhausted, Unsupported
from .definite_assignment import _offset
from .direct_calls import IndexLimit, Unresolved
from .event_order import _Unknown
from .handle_syntax import call, module
from .native_positions import PositionProgram, PositionStore, need
from .optional_syntax import _external
from .shape_schema import digest
from .storage_branches import FLAGS, NOTES, Prefix, checked_arm, checked_rows, _matches
from .structure import position
from .ticket_returns import _one


def bind(obj):
    from .contracts import _require, _shape
    _require(type(obj) is dict)
    selection = obj.get("selection")
    if selection == "pair":
        _shape(obj, "selection", "inputs", "argument", "originArgument", "expect")
        _require(obj["expect"] in ("same-array", "same-position")
                 and type(obj["originArgument"]) is int and 0 <= obj["originArgument"] < 8
                 and obj["originArgument"] != obj["argument"], "expected distinct position arguments")
    elif selection == "difference":
        _shape(obj, "selection", "inputs", "argument")
    else:
        _shape(obj, "selection", "inputs")
        _require(selection == "expression", "expected a position pair or a subtraction")
    _require(obj["inputs"] in ("zero", "booleans")
             and type(obj.get("argument", 0)) is int and 0 <= obj.get("argument", 0) < 8,
             "expected scalar inputs and a valid argument index")
    return obj.copy()


def unknown(why):
    return dict(kind="pointer-origin", comparison="unknown", complete=False, status="unsupported",
                reasons=[why], assumptions=[])


def _notes(policy):
    return [*(FLAGS if policy["inputs"] == "booleans" else NOTES),
            "ordinary int arrays and built-in pointer arithmetic without hidden writes",
            "an endpoint may be one past the array, never a read or write there",
            "positions are relative to allocations, with differences only inside one array"]


def _validate(f, file, policy):
    scope, site, outer = f["scope"], f["site"], f["call"]
    cursor = f["parameters"][-1]["byteOffset"]["end"] if f["parameters"] else scope["byteOffset"]["start"]
    events = f["events"]
    need(type(events) is list and 1 <= len(events) <= 128)
    for event in events:
        at, step = event["at"], event["step"]
        cursor = _offset(at, scope, file, cursor)
        _offset(step["at"], at, file, at["byteOffset"]["start"])
        checked_arm(f["tests"], at, event["guard"])
        need(not event["guard"] or step["op"] in ("rebind", "store"))
    _offset(outer, scope, file, cursor)
    checked_arm(f["tests"], outer, f["guard"])
    args, selection = f["arguments"], policy["selection"]
    pick = policy.get("argument", 0)
    need(type(args) is list and max(pick, policy.get("originArgument", 0)) < len(args) <= 8)
    if selection == "expression":
        need(len(args) == 1 and site == args[0]["at"])
    else:
        need(site == outer)
    cursor = outer["byteOffset"]["start"] + 1
    for i, arg in enumerate(args):
        at = arg["at"]
        cursor = _offset(at, outer, file, cursor)
        if i == pick and selection != "pair":
            pair = arg["operands"]
            need(type(pair) is list and len(pair) == 2 and arg.keys() == {"at", "operands"})
            middle = _offset(pair[0]["at"], at, file, at["byteOffset"]["start"])
            _offset(pair[1]["at"], at, file, middle + 1)
            need(all(side.keys() == {"at", "value"} for side in pair))
        else:
            need(arg.keys() == {"at", "value"})
    need(cursor < outer["byteOffset"]["end"])


def _row(f, policy, row):
    state = PositionStore()
    for event in f["events"]:
        if _matches(row, f["tests"], event["guard"]):
            state.apply(event["step"])
    args = f["arguments"]
    if policy["selection"] == "pair":
        positions = [state.argument(arg) for arg in args]
        a, b = positions[policy["argument"]], positions[policy["originArgument"]]
        need(a is not None and b is not None)
    else:
        pick = policy.get("argument", 0)
        for i, arg in enumerate(args):
            if i != pick:
                state.argument(arg)
        a, b = (state.ref_value(side["value"]) for side in args[pick]["operands"])
    # Do not form even a speculative difference between independent arrays.
    return [list(a), list(b)], (a[1] - b[1] if a[0] == b[0] else None)


def replay(f, side, file):
    policy = bind(f["policy"])
    need(side["language"] in ("c", "cpp") and f["site"]["line"] == side["line"]
         and f["assumptions"] == _notes(policy))
    rows = checked_rows(f, side, file, allow_no_tests=True, allow_no_params=True)
    need(rows, "no reaching position pair")
    _validate(f, file, policy)
    positions, differences, separate, matching = [], [], [], []
    for row in rows:
        pair, diff = _row(f, policy, row)
        positions.append(pair)
        differences.append(diff)
        if diff is None:
            separate.append(row)
        if diff is None or policy.get("expect") == "same-position" and diff != 0:
            matching.append(row)
    return dict(comparison="present" if matching else "absent", reachedRows=rows,
                reachedCount=len(rows), positions=positions, differences=differences,
                separateRows=separate, separateCount=len(separate), matchingRows=matching)


def describe(flow, file, node, unit, *, contract):
    try:
        lang, fn = unit.lang, unit.node
        need(lang in ("c", "cpp"), "expected native array positions")
        outer = node
        if contract["selection"] == "expression":
            need(node.type == "binary_expression" and node.parent.type == "argument_list",
                 "select a single position subtraction in a call")
            outer = node.parent.parent
        stmt = outer.parent
        need(stmt and stmt.type == "expression_statement" and _one(stmt) == outer,
             "expected a standalone observation")
        name, args = call(outer, lang)
        module(flow.ev, file, lang, fn)
        _external(fn, {name})
        pick = contract.get("argument", 0)
        need(max(pick, contract.get("originArgument", 0)) < len(args) <= 8, "missing argument")
        syntax = PositionProgram(lang, name, contract["inputs"])
        prefix = Prefix(fn, lang, stmt, contract["inputs"], flow.ev, file, expressions=syntax)
        arguments = [syntax.argument(arg, i == pick and contract["selection"] != "pair")
                     for i, arg in enumerate(args)]
        f = dict(kind="pointer-origin", status="solved", complete=True, reasons=[],
                 assumptions=_notes(contract), policy=contract, scope=position(fn),
                 site=position(node), call=position(outer), events=syntax.events,
                 arguments=arguments, parameters=prefix.positions, inputCount=1 << len(prefix.params),
                 guard=prefix.guards, tests=prefix.tests, exits=prefix.exits)
        f.update(replay(f, dict(language=lang, **f["site"]), file))
        f["evidenceTag"] = digest(f)
        return f
    except (Exhausted, IndexLimit, RecursionError):
        return dict(unknown("array position budget exceeded"), status="exhausted")
    except (_Unknown, Unresolved, Unsupported) as err:
        return unknown(str(err) or "unsupported position prefix")


def verified(f, side, path):
    need(f["evidenceTag"] == digest({k:v for k,v in f.items() if k != "evidenceTag"}))
    result = replay(f, side, path)
    need(digest(result) == digest({k:f[k] for k in result}))
    return result


def check(f, side, path):
    if f.get("comparison") == "present":
        return "position-mismatch", None
    try:
        need(verified(f, side, path)["comparison"] == "absent")
        return None, f["policy"]
    except (ValueError, KeyError, TypeError, IndexError, RecursionError, AttributeError):
        return "unverified", None


def brief(f, info):
    policy = f["policy"]
    info.update(conditional=True, comparison=f["comparison"], **policy,
                reachedCount=f["reachedCount"], separateCount=f["separateCount"],
                differences=f["differences"])
    if f["matchingRows"]:
        info["witnessRow"] = f["matchingRows"][0]
        info["positions"] = f["positions"][f["reachedRows"].index(info["witnessRow"])]
