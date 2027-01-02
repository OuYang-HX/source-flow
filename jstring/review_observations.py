"""Negative answers to opt-in protocol and finite text questions."""
from __future__ import annotations

from . import handle_disposition as disposition
from .decision_errors import Unsupported
from .review_inputs import _site
from .review_questions import select_question
from .review_queue import _clear, _rows


def _point(point, path):
    return _clear(point) and _site(dict(file=path, line=point.get("line"), byteOffset=point.get("byteOffset")))


def _shape(f, side, path):
    from .guards import _MAX_EVIDENCE, _MAX_PARAMS, _MAX_STEPS
    from .text_shape import REGIONS, symbol
    if f.get("comparison") == "present":
        return "match", None
    if f.get("comparison") != "absent":
        return "unknown", None
    params, items, size = f.get("parameters"), f.get("evidence"), f.get("inputs")
    other, excluded = f.get("other"), f.get("excluded")
    if f["kind"] == "text-structure":
        from .text_structure import valid
        if not valid(f.get("syntax")):
            return "unverified", None
        policy = f["syntax"]
    else:
        if (f.get("region") not in REGIONS or not symbol(f.get("symbol"))
                or type(f.get("minimum")) is not int or not 1 <= f["minimum"] <= 1024):
            return "unverified", None
        policy = f["region"], f["symbol"], f["minimum"]
    if (f.get("scope") != "composed-text" or type(params) is not list or len(params) > _MAX_PARAMS
            or type(size) is not int or size != 1 << len(params) or f.get("matching") != []
            or not _rows(other, size) or not other or not _rows(excluded, size)
            or sorted(other + excluded) != list(range(size))
            or type(f.get("steps")) is not int or not 0 <= f["steps"] <= _MAX_STEPS
            or type(items) is not list or not 0 < len(items) <= _MAX_EVIDENCE
            or not all(_site(p) and p["file"] == path for p in items)
            or [p["byteOffset"] for p in items if p.get("role") == "selected read"] != [side.get("byteOffset")]):
        return "unverified", None
    for p in params:
        if (not _point(p, path) or p.get("changesMatch") is not False
                or type(p.get("changesReach")) is not bool or type(p.get("changesValue")) is not bool):
            return "unverified", None
    return None, policy


def _replay(events, path, model, hidden):
    """Check the identity/slot history before using a negative result."""
    states, slots = [], {}
    extra = ("otherAcquire",) if model == "typestate" else disposition.EXTRA.get(model, ())
    if model == "views":
        extra = ("otherAcquire","clear")
        local_views = {}
    pending = None
    total = 0
    for event in events:
        if not _clear(event):
            return None
        role, idx, sites = event.get("role"), event.get("handle"), event.get("sites")
        if (type(idx) is not int or idx < 0 or type(sites) is not list
                or not 1 <= len(sites) <= 7 or not all(_point(p, path) for p in sites)):
            return None
        total += len(sites)
        if total > 256 or pending is not None and role != "lost":
            return None
        if role in ("otherAcquire", "otherRelease", "clear") and role not in extra:
            return None
        charge = model == "peak-cost" and role == "acquire"
        if (("units" in event) != (charge and not hidden)
                or ("overBudget" in event) != (charge and hidden)
                or hidden and charge and event["overBudget"] is not False):
            return None
        if role=="derive" and model=="views":
            parent = event.get("parent")
            if (idx != len(states) or idx>=32 or type(parent) is not int
                    or not 0 <= parent < idx or states[parent]!="live"
                    or parent not in slots.values() and
                       (len(sites)==1 or local_views.get(parent)!=sites[0])):
                return None
            if len(sites)>1:
                # Only the creating call can refer to an unbound temporary.
                # Returning a view adds a normal outer binding below.
                local_views[idx] = sites[0]
            states.append("live")
        elif role in disposition.ACQUIRE:
            if idx != len(states) or len(sites) != 1 or idx >= 32:
                return None
            states.append("live")
        elif idx >= len(states) or states[idx] == "lost":
            return None
        elif role == "bind":
            slot = event.get("slot")
            if type(slot) is not int or not 0 <= slot <= len(slots) or len(sites) != 2:
                return None
            if (model=="views" and idx in local_views and idx not in slots.values()
                    and local_views[idx]!=sites[1]):
                return None
            old = slots.get(slot)
            slots[slot] = idx
            if old is not None and old not in slots.values() and states[old] == "live":
                pending = old, slot, sites[0]
        elif role == "lost":
            if (type(event.get("slot")) is not int or len(sites) != 1
                    or pending != (idx, event["slot"], sites[0])):
                return None
            pending = None
            states[idx] = "lost"
        elif role in ("refresh","mark","withdraw") and model == "views" and (
                idx in slots.values() or role == "withdraw" and len(sites)>1 and local_views.get(idx)==sites[0]):
            if states[idx] != "live":
                return None
        elif role == "transition" and model == "typestate" and idx in slots.values():
            if states[idx] != "live":
                return None
        elif role in ("use", "clear", *disposition.RELEASE) and (
                idx in slots.values() or model=="views" and len(sites)>1 and local_views.get(idx)==sites[0]):
            if role in disposition.RELEASE:
                if model == "peak-cost" and states[idx] == "released":
                    return None
                states[idx] = "released"
        else:
            return None
    return None if pending is not None else states


def _handle(f, side, path):
    if f.get("comparison") == "present":
        return "event", None
    if f.get("comparison") != "absent":
        return "unknown", None
    if f.get("model")=="keyed":
        from .keyed_review import verify
        return verify(f,side,path)
    if f.get("model")=="release-exit":
        from .handle_exits import verify
        return verify(f,side,path)
    if "branches" in f or "paths" in f:
        from .conditional_handles import verify
        return verify(f, side, path, _single_handle)
    return _single_handle(f, side, path)


def _single_handle(f, side, path):
    events, model = f.get("events"), f.get("model")
    idx = f.get("selectedHandle")
    if (model not in disposition.MODELS or type(events) is not list
            or not 1 <= len(events) <= 96 or type(idx) is not int or not _point(side, path)
            or type(f.get("summaries")) is not int or not 0 <= f["summaries"] <= 16):
        return "unverified", None
    hidden = f.get("amountsHidden") is True
    if hidden and (model != "peak-cost" or any(k in f for k in ("peak", "current", "maximum"))):
        return "unverified", None
    states = _replay(events, path, model, hidden)
    if (not states or states != f.get("handles") or not 0 <= idx < len(states)
            or events[-1]["handle"] != idx
            or len(events[-1]["sites"]) != 1
            or events[-1]["sites"][0]["byteOffset"] != side["byteOffset"]):
        return "unverified", None
    if hidden:
        site = f.get("witnessEvent")
        if (events[-1]["role"] != "use" or "witnessEvent" not in f or site is not None and
                (type(site) is not int or not 0 <= site < len(events) or events[site]["role"] != "acquire")):
            return "unverified", None
        return None, (model, "hidden")
    try:
        if model == "views":
            from .handle_views import signature
            return None, signature(f)
        if model == "typestate":
            from .handle_typestate import signature
            return None, signature(f)
        found, fields, witness = disposition.assess(model, states, events, at_end=f.get("atEnd"),
                                                     maximum=f.get("maximum"))
    except Unsupported:
        return "unverified", None
    if witness is not None:
        fields["witnessEvent"] = witness
    if found or any(k not in f or type(f[k]) is not type(v) or f[k] != v for k, v in fields.items()):
        return "unverified", None
    return None, (model, f.get("maximum"))


def _influence(f, side, path, *, aligned=False):
    if f.get("model")=="integers":
        from .integer_influence import check
        return check(f,side,path)
    from .input_influence import CASE_MODELS, MODELS
    comparison = f.get("comparison")
    if not aligned and comparison in ("changes", "reach-only"):
        return "influence", None
    if comparison not in ("changes", "reach-only", "stable"):
        return "unknown", None
    different, reach = f.get("changesValue"), f.get("changesReach")
    if (type(different) is not bool or type(reach) is not bool
            or comparison != ("changes" if different else "reach-only" if reach else "stable")):
        return "unverified", None
    kind = f.get("model")
    digits, selected = f.get("radices"), f.get("selected")
    sql = kind == "sql-boolean" or kind in CASE_MODELS
    if (kind not in MODELS or sql != (side["language"] == "sql")
            or f.get("inputOrder") != ("columns" if sql else "parameters")
            or f.get("witnessOrder") != "last-fastest"
            or type(digits) is not list or not 1 <= len(digits) <= 16
            or not all(type(r) is int and (r == 2 or sql and r == 3) for r in digits)
            or len(set(digits)) != 1 or not _rows(selected, len(digits)) or not selected
            or not _site(f.get("point")) or f["point"]["file"] != path
            or f["point"]["byteOffset"] != side.get("byteOffset")):
        return "unverified", None
    count, reached, evidence = f.get("rows"), f.get("reached"), f.get("evidence")
    if (type(count) is not int or count > 65536 or count != digits[0] ** len(digits)
            or type(reached) is not int or not 0 < reached <= count
            or reach and reached == count or different and reached < 2
            or not reach and reached % (digits[0] ** len(selected))
            or (kind == "boolean" or sql) and reached != count
            or type(evidence) is not list or not 1 <= len(evidence) <= 1024 or not all(map(_site, evidence))):
        return "unverified", None
    for key, required in (("changeWitness", different), ("reachWitness", reach)):
        if key not in f:
            continue  # Raw witnesses are omitted in the default review.
        witness = f[key]
        if required:
            if (type(witness) is not list or len(witness) != 2
                    or not all(type(v) is int and 0 <= v < count for v in witness)
                    or witness[0] == witness[1]):
                return "unverified", None
            a, b = witness
            for i in reversed(range(len(digits))):
                if i not in selected and a % digits[i] != b % digits[i]:
                    return "unverified", None
                a //= digits[i]
                b //= digits[i]
        elif witness is not None:
            return "unverified", None
    role = "column" if sql else "parameter"
    indices = {p["index"] for p in evidence if p.get("role") == role and type(p.get("index")) is int
               and p["file"] == path}
    if indices != set(range(len(digits))):
        return "unverified", None
    if kind in CASE_MODELS:
        roles = [p.get("role") for p in evidence]
        if (f.get("scope") != "sql-case" or f.get("nulls") not in ("possible", "absent")
                or digits[0] != (3 if f["nulls"] == "possible" else 2)
                or not all(p["file"] == path and side["byteOffset"]["start"] <= p["byteOffset"]["start"]
                           and p["byteOffset"]["end"] <= side["byteOffset"]["end"] for p in evidence)
                or not all(role in ("column", "condition", "text literal") for role in roles)
                or roles.count("column") != len(digits) or not 1 <= roles.count("condition") <= 32
                or roles.count("text literal") != roles.count("condition") + 1):
            return "unverified", None
    shape = ()
    if kind == "arguments":
        mask, size = f.get("outputMask"), f.get("argumentCount")
        if (f.get("scope") != "call-arguments" or f.get("domain") != "binary-integers" or len(digits) > 8
                or reached != count or type(mask) is not int or type(size) is not int
                or not 1 <= size <= 8 or not 0 < mask < 1 << size
                or "storage" in f and f["storage"] not in ("indexed", "fields")):
            return "unverified", None
        outputs = [p for p in evidence if p.get("role") == "observed argument"]
        if ([p.get("index") for p in outputs] != [j for j in range(size) if mask & (1 << j)]
                or any(type(p.get("index")) is not int or p["file"] != path
                       or not side["byteOffset"]["start"] < p["byteOffset"]["start"]
                       or p["byteOffset"]["end"] >= side["byteOffset"]["end"] for p in outputs)):
            return "unverified", None
        shape = mask, size, f.get("storage")
    elif kind == "returns":
        if (f.get("scope") not in ("procedure", "single-return") or len(digits) > 8
                or f["scope"] == "procedure" and reached != count
                or not any(p.get("role") == "observed return" for p in evidence)):
            return "unverified", None
        shape = f["scope"]
    elif kind == "symbol":
        from .text_shape import REGIONS, symbol
        if (not symbol(f.get("symbol")) or f.get("region") not in REGIONS
                or type(f.get("minimum")) is not int or not 1 <= f["minimum"] <= 1024):
            return "unverified", None
        shape = f["symbol"], f["region"], f["minimum"]
    elif kind in ("structure", "sql-structure"):
        from .text_structure import valid
        if not valid(f.get("syntax")):
            return "unverified", None
        shape = f["syntax"]
    return None, (kind, digits, selected, shape)


def _margins(model, info, size):
    from .argument_relation import _formula

    def pair(box):
        return (type(box) is list and len(box) == 2 and all(type(x) is int for x in box)
                and -32767 <= box[0] <= box[1] <= 32767)

    if (not _clear(info) or not pair(info.get("parameter")) or type(info.get("ranges")) is not list
            or len(info["ranges"]) != size or not all(map(pair, info["ranges"]))
            or any(type(info.get(k)) is not int for k in ("minimumMargin", "independentMinimum", "residual"))):
        return False
    if model in ("storage","tail"):
        if (type(info.get("unit")) is not int or not 1 <= info["unit"] <= 32767
                or type(info.get("extra")) is not int or not 0 <= info["extra"] <= 32767):
            return False
    weights, constant = _formula(dict(info, model=model))
    lo = min(r[0] for r in info["ranges"])
    least = most = constant
    for w, (a, b) in zip(weights, info["ranges"], strict=True):
        least += min(w*a, w*b)
        most += max(w*a, w*b)
    return (least <= info["residual"] <= most and info["independentMinimum"] == min(lo, least)
            and info["minimumMargin"] == min(lo, info["residual"]) >= 0)


def _relation(f, side, path):
    from .argument_relation import AXES, FORM_MODELS
    from .review_inputs import _graph
    if f.get("comparison") == "present":
        return "range", None
    if f.get("comparison") != "absent":
        return "unknown", None
    site = f.get("site")
    model, nodes, roots = f.get("model"), f.get("nodes"), f.get("roots")
    sql = side["language"] == "sql"
    scope = "sql-projection-components" if sql else "snapshot-return-components"
    if model in FORM_MODELS:
        from .inequalities import verify
        if not verify(f):
            return "unverified", None
        size, count = f["dimensions"]
    else:
        if type(model) is not str or model not in AXES or f.get("axes") != [*AXES[model], "remaining"]:
            return "unverified", None
        size, count = len(AXES[model]), len(AXES[model])+1
    if (not _site(site) or site["file"] != path or site["byteOffset"] != side.get("byteOffset")
            or type(roots) is not list or type(nodes) is not list or len(roots) != size
            or not all(type(i) is int and 0 <= i < len(nodes) for i in roots) or roots[0] != 0
            or f.get("scope") != scope or type(f.get("callerCases")) is not int
            or not 1 <= f["callerCases"] <= 64 or type(f.get("tests")) is not list
            or len(f["tests"]) != f["callerCases"]):
        return "unverified", None
    for cases in f["tests"]:
        if type(cases) is not list or len(cases) != count or not all(c is True for c in cases):
            return "unverified", None
    end = site["byteOffset"]["start"]
    for i in roots:
        pos = nodes[i].get("site") if _clear(nodes[i]) else None
        if (not _site(pos) or pos["file"] != path or not end < pos["byteOffset"]["start"]
                or pos["byteOffset"]["end"] >= site["byteOffset"]["end"]):
            return "unverified", None
        end = pos["byteOffset"]["end"]
    if _graph(f, path, nodes[0]["site"]["byteOffset"], bounds=True, roots=roots, dependency=sql):
        return "unverified", None
    if sql:
        from .sql_relation import verify
        if not verify(f,path):
            return "unverified", None
    if model == "tail":
        from .argument_tail import verify
        if not verify(f):
            return "unverified", None
        return None, (model, f["tail"]["policyTag"], f["bindingTag"] if sql else None)
    if "tail" in f:
        return "unverified", None
    if model not in FORM_MODELS and "numeric" in f and not _margins(model, f["numeric"], len(roots)):
        return "unverified", None
    if sql:
        return None, (model, f["bindingTag"])
    return None, (model, size, count) if model in FORM_MODELS else model


def select_observations(report, question):
    name = question.replace("-", "_")
    if name == "argument_transfer":
        from .argument_transfer import check
        return select_question(report, name, question, check)
    if name == "argument_language":
        from .argument_language import check
        return select_question(report, name, question, check)
    if name == "return_region":
        from .return_region import check
        return select_question(report, name, question, check)
    if name == "loop_progress":
        from .loop_progress import check
        return select_question(report, name, question, check)
    if name == "value_schema":
        from functools import partial
        from .value_schema import check
        return select_question(report, name, question, partial(check, schemas={}))
    if name == "guarded_range":
        from .guarded_range import check, comparison_notes
        return select_question(report,name,question,check,assumptions=comparison_notes)
    if name == "condition_state":
        from .condition_state import check
        from .guarded_range import comparison_notes
        return select_question(report,name,question,check,assumptions=comparison_notes)
    if name == "integer_contract":
        from .integer_contract import check
        return select_question(report,name,question,check)
    if name == "result_use":
        from .result_use import check
        return select_question(report,name,question,check)
    if name == "definition_use":
        from .definition_use import check
        return select_question(report,name,question,check)
    if name == "evaluation_gate":
        from .evaluation_gate import check
        return select_question(report,name,question,check)
    if name == "expression_reuse":
        from .expression_reuse import check
        return select_question(report,name,question,check)
    if name == "argument_uniqueness":
        from .argument_uniqueness import check
        return select_question(report,name,question,check)
    if name == "local_scope":
        from .local_scope import check
        return select_question(report,name,question,check)
    if name == "switch_dispatch":
        from .switch_dispatch import check
        return select_question(report,name,question,check)
    if name == "handler_response":
        from .handler_response import check
        return select_question(report,name,question,check)
    if name == "object_writes":
        from .object_writes import check
        return select_question(report,name,question,check)
    if name == "object_comparison":
        from .object_comparison import check
        return select_question(report,name,question,check)
    if name == "exception_declaration":
        from .exception_declaration import check
        return select_question(report,name,question,check)
    if name == "optional_value":
        from .optional_value import check
        return select_question(report,name,question,check)
    if name == "definite_assignment":
        from .definite_assignment import check
        return select_question(report,name,question,check)
    if name == "text_window":
        from .text_window import check
        return select_question(report,name,question,check)
    if name == "pointer_origin":
        from .pointer_origin import check
        return select_question(report,name,question,check)
    if name == "boolean_contract":
        from .boolean_contract import check
        return select_question(report,name,question,check)
    if name == "sequence_boundary":
        from .sequence_boundary import check
        return select_question(report,name,question,check)
    if name == "object_contract":
        from .object_contract import check
        return select_question(report, name, question, check)
    if name == "class_hierarchy":
        from .class_hierarchy import check
        return select_question(report, name, question, check)
    if name == "call_progress":
        from .call_progress import check
        return select_question(report, name, question, check)
    if name == "event_requirement":
        from .review_requirements import check
        return select_question(report, name, question, check)
    if name == "monitor_scope":
        from .monitor_scope import check
        return select_question(report, name, question, check)
    if name == "member_policy":
        from .member_policy import check
        return select_question(report, name, question, check)
    if name == "object_sharing":
        from .review_sharing import check
        return select_question(report, name, question, check)
    if name == "text_acceptance":
        from .text_acceptance import check
        return select_question(report, name, question, check)
    if name == "argument_policy":
        from .review_dependency import check_policy
        return select_question(report, name, question, check_policy)
    if name == "argument_dependency":
        from .review_dependency import check
        return select_question(report, name, question, check)
    choices = {"argument_relation": _relation, "text_shape": _shape, "text_structure": _shape,
               "handle_state": _handle, "input_influence": _influence}
    return select_question(report, name, question, choices[name])
