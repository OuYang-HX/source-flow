"""Shared checks for question-specific queues over internal snapshot reports."""
from collections import Counter

from .languages import LANGUAGES
from .review_queue import _clear, _consistent


def _retain(item, name, check, compare=None, *, assumptions=None):
    path, status = item.get("file"), item.get("status")
    if (not _clear(item) or type(path) is not str or not path
            or status not in ("added", "changed", "unresolved")):
        return "unverified"
    sides = ("after",) if status == "added" else ("after", "before")
    if status == "added" and "before" in item:
        return "unverified"
    expected = {s + "-" + name + "-conditional-domain" for s in sides}
    allowed = expected | ({"added"} if status == "added" else {
        "edited-selection", "scope-changed", "position-not-mapped", name + "-changed"})
    reasons = item.get("reasons")
    if type(reasons) is not list or not all(type(r) is str for r in reasons):
        return "unverified"
    model = None
    for key in sides:
        side = item.get(key)
        if (not _clear(side) or side.get("file", path) != path or type(side.get("language")) is not str
                or side["language"] not in LANGUAGES or type(side.get("facts")) is not dict
                or side["facts"].keys() != {name}):
            return "unverified"
        f = side["facts"][name]
        if (not _clear(f) or f.get("kind") != name.replace("_", "-") or f.get("complete") is not True
                or f.get("status") != "solved" or f.get("reasons") != []):
            return "unknown"
        if (type(f.get("assumptions")) is not list or not f["assumptions"]
                or not all(type(a) is str and a for a in f["assumptions"])):
            return "unverified"
        reason, model_key = check(f, side, path)
        if reason is not None:
            return reason
        here = side["language"], f["assumptions"] if assumptions is None else assumptions(f), model_key
        if model is not None and model != here:
            return "unverified"
        model = here
    if (len(reasons) != len(set(reasons)) or not expected <= set(reasons) <= allowed
            or status == "added" and "added" not in reasons):
        return "unverified"
    if compare is not None:
        return "unpaired" if status=="added" else compare(item)
    return None


def select_question(report, name, question, check, *, compare=None, assumptions=None):
    if (type(report) is not dict or report.get("mode") not in ("mapped", "paired", "snapshot")
            or report.get("analyses") != [name] or report.get("contractApplied") is not True
            or "textAlignment" in report or "booleanAlignment" in report or "observationAlignment" in report
            or type(report.get("items")) is not list
            or any(type(i) is not dict for i in report["items"])):
        expected = ("a component review of selected arguments" if name == "argument_sources"
                    else f"a review of {name} with an explicit contract")
        raise ValueError(f"{question} requires {expected}")
    pending = [i for i in report["items"] if i.get("needsReview") is not False]
    valid = (type(report.get("schemaVersion")) is int and report["schemaVersion"] == 2
             and _consistent(report, pending)
             and (report["mode"] != "snapshot" or all(i["status"] == "added" for i in pending)))
    selected, reasons = [], Counter()
    for item in pending:
        reason = _retain(item, name, check, compare, assumptions=assumptions) if valid else "unverified"
        if reason:
            selected.append(item)
            reasons[reason] += 1
    return selected, dict(question=question, pending=len(pending), selected=len(selected),
                          deferred=len(pending)-len(selected), retainedByReason=dict(reasons))
