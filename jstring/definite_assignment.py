"""Distinguish explicit assignment, implicit defaults and missing values per input row."""
from .argument_sources import _LANGUAGES
from .assignment_syntax import Assignments, need
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved
from .event_order import _Unknown
from .handle_syntax import call, module
from .initialization import _ABSENT
from .name_checks import _ECMA
from .optional_syntax import _external
from .shape_schema import digest
from .storage_branches import FLAGS, NOTES, Prefix, checked_arm, checked_rows, _matches
from .structure import position
from .ticket_returns import _one


def bind(obj):
    from .contracts import _require, _shape
    _shape(obj, "argument", "inputs", "expect")
    _require(type(obj["argument"]) is int and 0 <= obj["argument"] < 8
             and obj["inputs"] in ("zero", "booleans") and obj["expect"] in ("written", "initialized"),
             "expected zero or Boolean inputs and a local assignment requirement")
    return obj.copy()


def unknown(why):
    return dict(kind="definite-assignment", comparison="unknown", complete=False, status="unsupported",
                reasons=[why], assumptions=[])


def _notes(policy):
    return [*(FLAGS if policy["inputs"] == "booleans" else NOTES),
            "a source-level local read at a direct call, regardless of compilation or runtime consequences",
            "explicit writes include zero and null, initialized also accepts Go and ECMAScript defaults"]


def _offset(p, outer, file, start):
    from .review_sharing import _point
    need(_point(p, file) and p["line"] >= outer["line"]
         and outer["byteOffset"]["start"] <= start <= p["byteOffset"]["start"]
         and p["byteOffset"]["end"] <= outer["byteOffset"]["end"])
    return p["byteOffset"]["end"]


def _slot(key, size):
    need(type(key) is int and 0 <= key < size)
    return key


def _operand(item, slots, count, params, pointer, inputs):
    op = item["op"]
    if op == "parameter":
        _slot(item["index"], len(params))
        need(not pointer and (pointer is None or inputs == "zero"))
    elif op == "read":
        src = _slot(item["slot"], count)
        need(pointer is None or slots[src]["pointer"] == pointer)
    elif op == "address":
        src = _slot(item["slot"], count)
        need(pointer and not slots[src]["pointer"])
    else:
        need(op == ("null" if pointer else "constant"))


def _events(f, file, lang):
    params, slots, events = f["parameters"], f["locals"], f["events"]
    site, scope, policy = f["site"], f["scope"], f["policy"]
    need(type(slots) is list and 1 <= len(slots) <= 32 and type(events) is list and 1 <= len(events) <= 128)
    cursor = (params[-1]["byteOffset"]["end"] if params else scope["byteOffset"]["start"])
    count = 0
    for event in events:
        at, target, value = event["at"], event["target"], event["value"]
        cursor = _offset(at, scope, file, cursor)
        need(cursor <= site["byteOffset"]["start"])
        middle = _offset(target, at, file, at["byteOffset"]["start"])
        checked_arm(f["tests"], at, event["guard"])
        k = _slot(event["slot"], len(slots))
        slot = slots[k]
        declaration = event["declaration"]
        need(type(declaration) is bool and type(slot["pointer"]) is bool and type(slot["fixed"]) is bool
             and (not slot["pointer"] or lang in {"c","cpp"}))
        if k == count:
            need(slot["at"] == target and ((lang == "python" and not declaration)
                 or lang != "python" and declaration and not event["guard"]))
            count += 1
        else:
            need(k < count and not declaration)
        if value is None:
            need(declaration and not (slot["fixed"] and lang in _ECMA))
        else:
            _offset(value["at"], at, file, middle)
            _operand(value, slots, count, params, slot["pointer"], policy["inputs"])
            need(not (declaration and value["op"] == "read" and value["slot"] == k),
                 "initializer reads its own binding")
    args, selected = f["arguments"], policy["argument"]
    need(count == len(slots) and type(args) is list and selected < len(args) <= 8)
    cursor = site["byteOffset"]["start"] + 1
    for item in args:
        cursor = _offset(item["at"], site, file, cursor)
        _operand(item, slots, count, params, None, policy["inputs"])
    need(args[selected]["op"] == "read" and cursor < site["byteOffset"]["end"])
    return args[selected]["slot"]


def _classify(f, lang, row, selected):
    # A missing earlier operand is not proof of a later successful assignment.
    assigned, defaults = {}, set()
    def readable(value):
        if value["op"] == "read":
            k = value["slot"]
            need(k in assigned or k in defaults, "earlier local read is not initialized")

    for index, event in enumerate(f["events"]):
        if not _matches(row, f["tests"], event["guard"]):
            continue
        key = event["slot"]
        if event["declaration"] and event["value"] is None and (lang == "go" or lang in _ECMA):
            defaults.add(key)
        if event["value"] is not None:
            readable(event["value"])
            need(key not in assigned or not f["locals"][key]["fixed"], "multiple writes to fixed local")
            assigned[key] = index
    for i, argument in enumerate(f["arguments"]):
        if i != f["policy"]["argument"]:
            readable(argument)
    if selected in assigned:
        return "assigned", assigned[selected]
    if selected in defaults:
        return "go-zero" if lang == "go" else "js-undefined", None
    need(lang in _ABSENT)
    return _ABSENT[lang], None


def replay(f, side, file):
    policy, lang = bind(f["policy"]), side["language"]
    need(lang in _LANGUAGES and side["line"] == f["site"]["line"] and f["assumptions"] == _notes(policy))
    reached = checked_rows(f, side, file, allow_no_tests=True, allow_no_params=True)
    need(reached, "no reaching assignment row")
    selected = _events(f, file, lang)
    states, writers, missing = [], [], []
    for row in reached:
        state, writer = _classify(f, lang, row, selected)
        states.append(state)
        writers.append(writer)
        if state != "assigned" and (policy["expect"] == "written" or state not in ("go-zero", "js-undefined")):
            missing.append(row)
    return dict(comparison="present" if missing else "absent", selectedSlot=selected,
                reachedRows=reached, missingRows=missing, reachedCount=len(reached),
                missingCount=len(missing), states=states, reachingWrites=writers)


def describe(flow, file, node, unit, *, contract):
    try:
        fn, lang, stmt = unit.node, unit.lang, node.parent
        need(lang in _LANGUAGES and stmt and stmt.type == "expression_statement" and _one(stmt) == node,
             "select one standalone call")
        observer, args = call(node, lang)
        need(contract["argument"] < len(args) <= 8, "missing argument")
        module(flow.ev, file, lang, fn)
        _external(fn, {observer})
        syntax = Assignments(lang, observer, contract["inputs"])
        prefix = Prefix(fn, lang, stmt, contract["inputs"], flow.ev, file, expressions=syntax)
        f = dict(kind="definite-assignment", status="solved", complete=True, reasons=[],
                 policy=contract, assumptions=_notes(contract), site=position(node), scope=position(fn),
                 parameters=prefix.positions, tests=prefix.tests, exits=prefix.exits, guard=prefix.guards,
                 inputCount=1<<len(prefix.params), locals=syntax.slots, events=syntax.events,
                 arguments=[syntax.operand(arg) for arg in args])
        f.update(replay(f, dict(language=lang, **f["site"]), file))
        f["evidenceTag"] = digest(f)
        return f
    except (Exhausted, IndexLimit, RecursionError):
        return dict(unknown("conditional assignment budget exceeded"), status="exhausted")
    except (_Unknown, Unresolved, Unsupported) as err:
        return unknown(str(err) or "unsupported assignment prefix")


def verified(f, side, file):
    need(f["evidenceTag"] == digest({k:v for k,v in f.items() if k != "evidenceTag"}))
    result = replay(f, side, file)
    need(digest(result) == digest({k:f[k] for k in result}))
    return result


def check(f, side, path):
    if f.get("comparison") == "present":
        return "missing-assignment", None
    try:
        need(verified(f, side, path)["comparison"] == "absent")
        return None, f["policy"]
    except (ValueError, AttributeError, KeyError, TypeError, IndexError, RecursionError):
        return "unverified", None


def brief(f, info):
    policy = f["policy"]
    info.update(conditional=True, comparison=f["comparison"], argument=policy["argument"],
                expect=policy["expect"], inputs=policy["inputs"],
                reachedCount=f["reachedCount"], missingCount=f["missingCount"],
                states=sorted(set(f["states"])), pointer=f["locals"][f["selectedSlot"]]["pointer"],
                writeLines=sorted({f["events"][i]["at"]["line"] for i in f["reachingWrites"] if i is not None}))
    if f["missingRows"]:
        info["witnessRow"] = f["missingRows"][0]
