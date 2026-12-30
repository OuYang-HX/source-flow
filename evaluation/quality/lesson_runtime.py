"""Select source spans only in the registered Java classroom cohort.

The optional projection is an ablation on existing positions. It never
creates candidates, infers a weakness or alters the frozen rule library.
"""
from hashlib import sha256

from jstring import Inspector, Request
from . import lesson_scores as grades, lesson_syntax as syntax, syntax_lessons as lessons
from .replay import _check
from .scaling import digest, read


def _name(number):
    return f"U{number}.java"


def _at(record, data, *, reverse=False):
    points = record["hits"]
    _check(sha256(data).hexdigest() == record["sha256"], "different classroom file")
    if points is None or not points:
        return points
    file = _name(record["number"])
    view = Inspector({file: data})
    qs = [Request(file, p["start_byte"], p["end_byte"], "reachability") for p in points]
    if reverse:
        # Separate per-site requests on an independently constructed view.
        return list(reversed([view.decide(q).to_dict() for q in reversed(qs)]))
    return [r.to_dict() for r in view.decide_many(qs)]


def _projection(record, reply, site):
    """Treat a missing answer or missing positional proof as unresolved."""
    _check(type(reply) is dict and set(reply) == {"answer", "diagnostics", "reason"},
           "invalid decision record")
    if reply["reason"] != "solved":
        _check(reply["diagnostics"] and reply["reason"] in {
            "unsupported", "indeterminate", "exhausted",
            "invalid_source", "invalid_input"}, "unreported query failure")
        return "unknown"
    answer = reply["answer"]
    file = _name(record["number"])
    fact = answer["facts"]["reachability"]
    _check(answer["byteOffset"] == dict(start=site["start_byte"], end=site["end_byte"]) and
           answer["file"] == file and fact["kind"] == "block-reachability" and
           fact["complete"] is True and not fact["reasons"] and not reply["diagnostics"],
           "unsubstantiated complete result")
    if site["method_index"] is None:
        return "unknown"
    if fact.get("mayReach") is True:
        return "retain"
    if fact.get("mayReach") is not False or not fact.get("evidence"):
        return "unknown"
    # Only block and statement proofs can apply to the exact selected site.
    if fact.get("scope") not in ("block", "statement") or fact["reachedBlocks"]:
        return "unknown"
    if fact["scope"] == "block" and (not fact["selectedBlocks"] or
                                      fact["selectedBlocks"] != fact["excludedBlocks"]):
        return "unknown"
    if fact["scope"] == "statement" and fact.get("basis") != "normal-completion":
        return "unknown"
    for item in fact["evidence"]:
        span = item["byteOffset"]
        _check(item["file"] == file and item["role"] and 0 <= span["start"] < span["end"],
               "unverified evidence location")
    return "exclude"


def observe(captured, archive, *, reverse=False):
    """Require the original archive and all its labels, even in reverse."""
    source = syntax._inputs(archive)
    out = {}
    cases = captured["cases"]
    for record in reversed(cases) if reverse else cases:
        number = record["number"]
        ordinal, code, methods, data = source.pop(_name(number))
        _check(ordinal == number and code == record["cwe"] and
               record["declarations"] == [[m["start_byte"], m["end_byte"]] for m in methods],
               "unregistered file or method")
        responses = _at(record, data, reverse=reverse)
        for answer in responses or ():
            if answer["reason"] == "solved":
                for step in answer["answer"]["facts"]["reachability"]["evidence"]:
                    span = step["byteOffset"]
                    a, b = span["start"], span["end"]
                    _check(step["file"] == _name(number) and 0 <= a < b <= len(data)
                           and data[a:b].decode().strip() and step["line"] == 1 + data[:a].count(b"\n"),
                           "invalid positional support")
        out[str(number)] = responses
    _check(not source, "missing classroom file")
    return out


def grade(captured, responses):
    _check(digest(lessons.RESULT) == syntax._REGISTRATION, "changed method registration")
    registration = read(lessons.RESULT)
    _, _, rules = syntax._pack()
    _check(captured["rules"] == rules and captured["rules_sha256"] == syntax._RULES and
           captured["archive_sha256"] == syntax._ARCHIVE and
           captured["declarations_sha256"] == "bba687979e92638ac52d9a76cd49c5e276761684900d5884a7c428de977a35ba",
           "changed locator")
    eligible = {str(case["number"]) for group in registration["groups"] if group["eligible"]
                for case in group["cases"]}
    _check(set(responses) == eligible and len(eligible) == 395, "incomplete answers")
    decisions = {}
    for record in captured["cases"]:
        key = str(record["number"])
        replies = responses[key]
        if record["hits"] is None:
            _check(replies is None, "answered without a rule")
            decisions[key] = None
        else:
            decisions[key] = [_projection(record, reply, hit)
                              for hit, reply in zip(record["hits"], replies, strict=True)]
    result = grades.grade(registration, captured, decisions)
    overall = result["overall"]
    for subset, counts in (("all", (310, 518)), ("calibration", (80, 144)), ("held", (230, 374))):
        part = overall[subset]
        _check((part["positives"], part["negatives"]) == counts, "changed method denominator")
    return result
