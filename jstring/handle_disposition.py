"""Bounded questions over an ordered, validated history of opaque handles."""
from __future__ import annotations

from .decision_errors import Unsupported

RELEASE_MODELS = ("double-release", "wrong-family", "uncleared-release")
MODELS = ("views", "typestate", "released-use", "lost-reference", "outstanding-end", "peak-cost", *RELEASE_MODELS)
EXTRA = {"wrong-family": ("otherAcquire", "otherRelease"), "uncleared-release": ("clear",)}
ACQUIRE = ("acquire", "otherAcquire")
RELEASE = ("release", "otherRelease")


def terminal(model, role):
    return role in RELEASE if model in RELEASE_MODELS else role == "use"


def assess(model, states, events, *, at_end=False, maximum=None):
    """Return the predicate, explanatory fields and an optional witness event index."""
    last = events[-1]
    if not terminal(model, last["role"]):
        raise Unsupported("expected a direct release marker" if model in RELEASE_MODELS
                          else "expected a direct use marker")
    selected = last["handle"]
    if model == "outstanding-end":
        if at_end is not True:
            raise Unsupported("expected the final statement in the handle procedure")
        owed = [i for i, state in enumerate(states) if state != "released"]
        return bool(owed), dict(atEnd=True, outstanding=owed), None
    if model == "peak-cost":
        if type(maximum) is not int or not 0 <= maximum <= 32 * 32767:
            raise Unsupported("expected a valid cost limit")
        due, total, peak, site = {}, 0, 0, None
        for i, event in enumerate(events):
            role, idx = event["role"], event["handle"]
            if role == "acquire":
                units = event.get("units")
                if type(units) is not int or not 0 <= units <= 32767:
                    raise Unsupported("expected a small integer acquisition cost")
                due[idx] = units
                total += units
                if peak < total:
                    peak, site = total, i
            elif role == "release":
                if idx not in due:
                    raise Unsupported("cannot deduct a release twice")
                total -= due.pop(idx)
        return peak > maximum, dict(peak=peak, current=total, maximum=maximum), site
    if model == "lost-reference":
        return "lost" in states, {}, None
    if model == "released-use":
        return states[selected] == "released", {}, None
    previous, written, family = None, None, None
    for i, event in enumerate(events[:-1]):
        if event["handle"] != selected:
            continue
        role = event["role"]
        if role in ACQUIRE:
            family = role
        elif role in RELEASE:
            previous = i
        elif role == "use":
            written = i
        elif role == "clear":
            written = None
    if model == "double-release":
        return previous is not None, dict(previousRelease=previous), previous
    if previous is not None:
        raise Unsupported("expected a first release for this handle")
    if model == "wrong-family":
        mismatch = (family == "acquire") != (last["role"] == "release")
        return mismatch, dict(acquiredBy=family, releasedBy=last["role"]), None
    if model == "uncleared-release":
        return written is not None, dict(lastUnclearedWrite=written), written
    raise Unsupported("unknown disposition")


def public_cost(fact):
    """Keep per-acquisition budget checks without disclosing amounts in a default report."""
    if fact.get("comparison") == "support":
        return fact
    if "paths" in fact:
        # Each trace starts from its own empty ledger and may independently
        # re-use handle numbers. Never expose raw amounts on nested traces.
        return dict(fact, amountsHidden=True, paths=[public_cost(p) for p in fact["paths"]])
    result = {k: v for k, v in fact.items() if k not in ("peak", "current", "maximum")}
    due, total, events = {}, 0, []
    for event in fact["events"]:
        idx = event["handle"]
        if event["role"] == "acquire":
            due[idx] = event["units"]
            total += due[idx]
            event = {k: v for k, v in event.items() if k != "units"}
            event["overBudget"] = total > fact["maximum"]
        elif event["role"] == "release":
            total -= due.pop(idx)
        events.append(event)
    return dict(result, events=events, amountsHidden=True, witnessEvent=fact.get("witnessEvent"))
