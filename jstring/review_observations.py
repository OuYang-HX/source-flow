"""Negative answers to opt-in protocol and finite text questions."""
from __future__ import annotations

from .guards import _MAX_EVIDENCE, _MAX_PARAMS, _MAX_STEPS
from .review_inputs import _site
from .review_questions import select_question
from .review_queue import _clear, _rows
from .text_shape import REGIONS, symbol


def _point(point, path):
    return _clear(point) and _site(dict(file=path, line=point.get("line"), byteOffset=point.get("byteOffset")))


def _shape(f, side, path):
    if f.get("comparison") == "present":
        return "match", None
    if f.get("comparison") != "absent":
        return "unknown", None
    params, items, size = f.get("parameters"), f.get("evidence"), f.get("inputs")
    other, excluded = f.get("other"), f.get("excluded")
    if (f.get("region") not in REGIONS or not symbol(f.get("symbol"))
            or type(f.get("minimum")) is not int or not 1 <= f["minimum"] <= 1024
            or f.get("scope") != "composed-text" or type(params) is not list or len(params) > _MAX_PARAMS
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
    return None, (f["region"], f["symbol"], f["minimum"])


def _replay(events, path):
    """Check the identity/slot history before using a negative result."""
    states, slots = [], {}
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
        if role == "acquire":
            if idx != len(states) or len(sites) != 1 or idx >= 32:
                return None
            states.append("live")
        elif idx >= len(states) or states[idx] == "lost":
            return None
        elif role == "bind":
            slot = event.get("slot")
            if type(slot) is not int or not 0 <= slot <= len(slots) or len(sites) != 2:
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
        elif role in ("use", "release") and idx in slots.values():
            if role == "release":
                states[idx] = "released"
        else:
            return None
    return None if pending is not None else states


def _handle(f, side, path):
    if f.get("comparison") == "present":
        return "event", None
    if f.get("comparison") != "absent":
        return "unknown", None
    events, model = f.get("events"), f.get("model")
    idx = f.get("selectedHandle")
    if (model not in ("released-use", "lost-reference") or type(events) is not list
            or not 1 <= len(events) <= 96 or type(idx) is not int or not _point(side, path)
            or type(f.get("summaries")) is not int or not 0 <= f["summaries"] <= 16):
        return "unverified", None
    states = _replay(events, path)
    if (not states or states != f.get("handles") or not 0 <= idx < len(states)
            or events[-1]["role"] != "use" or events[-1]["handle"] != idx
            or len(events[-1]["sites"]) != 1
            or events[-1]["sites"][0]["byteOffset"] != side["byteOffset"]
            or (states[idx] != "live" if model == "released-use" else "lost" in states)):
        return "unverified", None
    return None, model


def select_observations(report, question):
    name = question.replace("-", "_")
    return select_question(report, name, question, _shape if name == "text_shape" else _handle)
