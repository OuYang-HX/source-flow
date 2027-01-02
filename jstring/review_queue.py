"""Question-specific views of internal, paired review reports. Never edit votes."""
from collections import Counter

from .languages import LANGUAGES
from .observation_names import INTEGER_CHANGES, QUESTIONS, REVIEW_QUESTIONS

_QUESTIONS = {
    "observation-change": ("input_influence", "observationAlignment", ("position", "column")),
    "boolean-change": ("boolean_outcomes", "booleanAlignment", ("position", "column")),
    "text-change": ("argument_sources", "textAlignment", ("position", "origins")),
}
_STATUSES = {"changed", "impacted", "unresolved", "unchanged", "added", "removed", "unpaired"}


def _clear(data):
    return (type(data) is dict and data.get("truncated", False) is False
            and data.get("limited", False) is False and data.get("omitted", 0) == 0
            and type(data.get("omitted", 0)) is int)


def _consistent(report, pending):
    summary = report.get("summary")
    if (not _clear(report) or not _clear(summary) or report.get("sourceErrors") != []
            or report.get("mappingLimited") != [] or type(report.get("pendingOnly", False)) is not bool
            or type(summary.get("total")) is not int or type(summary.get("needsReview")) is not int
            or summary["needsReview"] != len(pending)):
        return False
    counts = summary.get("byStatus")
    if (type(counts) is not dict or not counts.keys() <= _STATUSES
            or any(type(n) is not int or n <= 0 for n in counts.values())
            or sum(counts.values()) != summary["total"]
            or summary["total"] - counts.get("unchanged", 0) != len(pending)):
        return False
    actual = Counter()
    for item in report["items"]:
        status = item.get("status")
        if (type(status) is not str or status not in _STATUSES
                or item.get("needsReview") is not (status != "unchanged")):
            return False
        actual[status] += 1
    if report.get("pendingOnly"):
        if actual["unchanged"]:
            return False
        actual["unchanged"] = counts.get("unchanged", 0)
    if actual != Counter(counts):
        return False
    if "anchorPairing" in report:
        pair = report["anchorPairing"]
        if (not _clear(pair) or pair.get("edits") not in ("any","identifier","literal")
                or pair.get("limited") is not False or type(pair.get("paired")) is not int
                or not 0 <= pair["paired"] <= min(len(pending),1024)
                or pair["paired"] != sum(_anchor(item) for item in pending)):
            return False
    if "contextPairing" in report:
        pair = report["contextPairing"]
        if (not _clear(pair) or pair.get("limited") is not False or type(pair.get("paired")) is not int
                or not 0 <= pair["paired"] <= min(len(pending), 1024)
                or pair["paired"] != sum("edited-selection" in item["reasons"] for item in pending
                                        if type(item.get("reasons")) is list)):
            return False
    return True


def _boolean(fact, rows, column):
    n, counts, axes = fact.get("inputCount"), fact.get("counts"), fact.get("essential")
    nulls = fact.get("nulls")
    if (fact.get("kind") != "boolean-outcomes" or fact.get("status", "solved") != "solved"
            or fact.get("inputOrder") != ("columns" if column else "parameters")
            or (nulls not in ("possible", "absent") if column else "nulls" in fact)
            or type(n) is not int or not 1 <= n <= 16 or (3 if nulls == "possible" else 2) ** n != rows
            or type(counts) is not dict or counts.keys() != {"true", "false", "null"}
            or any(type(v) is not int or not 0 <= v <= rows for v in counts.values())
            or sum(counts.values()) != rows or (not column and counts["null"])
            or type(axes) is not list or len(axes) > n
            or any(type(i) is not int or not 0 <= i < n for i in axes) or axes != sorted(set(axes))):
        return None
    verdict = next(("always-" + k for k, v in counts.items() if v == rows), "mixed")
    if fact.get("verdict") != verdict or bool(axes) != (verdict == "mixed"):
        return None
    # SQL first-read order may differ. Only the alignment knows the permutation.
    return n, nulls, counts, len(axes) if column else axes


def _rows(group, size):
    return (type(group) is list and len(group) <= size
            and all(type(i) is int and 0 <= i < size for i in group) and group == sorted(set(group)))


def _text(fact, size, excluded):
    groups, params = fact.get("groups"), fact.get("parameters")
    if (fact.get("kind") != "argument-sources" or fact.get("scope") != "composed-text"
            or fact.get("status") != "solved" or type(fact.get("inputs")) is not int or fact["inputs"] != size
            or type(params) is not list or len(params) != size.bit_length() - 1
            or not _rows(fact.get("excluded"), size) or fact["excluded"] != excluded
            or type(groups) is not list or len(groups) > size):
        return None
    expected = "unreachable" if not groups else "fixed" if len(groups) == 1 else "varies"
    if fact.get("comparison") != expected:
        return None
    labels = [None] * size
    remaining = size - len(excluded)
    for label, group in enumerate(groups):
        if not group or type(group) is not list or len(group) > remaining or not _rows(group, size):
            return None
        for row in group:
            labels[row] = label
        remaining -= len(group)
    if remaining or [i for i, v in enumerate(labels) if v is None] != excluded:
        return None
    for i, param in enumerate(params):
        reach = value = False
        for row, left in enumerate(labels):
            right = labels[row | (1 << i)]
            reach |= (left is None) != (right is None)
            value |= left is not None and right is not None and left != right
        if not _clear(param) or param.get("changesValue") is not value or param.get("changesReach") is not reach:
            return None
    return groups


def _equal(item, name, order):
    if order == "paths":
        from .word_delta import equal
        return equal(item)
    if order == "origins":
        from .review_origin_delta import equal
        return equal(item)
    path, reasons = item.get("file"), item.get("reasons")
    conditional = {side + "-" + name + "-conditional-domain" for side in ("before", "after")}
    allowed = conditional | {"scope-changed", "position-not-mapped", "edited-selection", name + "-changed"}
    # review classifies even complete conditional facts as unresolved on
    # mapped spans. Only the requested contract can discharge that question.
    if (not _clear(item) or type(path) is not str or not path or item["status"] not in ("changed", "unresolved")
            or type(reasons) is not list or len(reasons) > len(allowed)
            or not all(type(r) is str and r in allowed for r in reasons)
            or not conditional.issubset(reasons) or len(reasons) != len(set(reasons))
            or (item["status"] == "changed") != bool({"position-not-mapped", "edited-selection"} & set(reasons))):
        return False
    facts = []
    for side in ("before", "after"):
        site = item.get(side)
        if (not _clear(site) or site.get("file", path) != path or type(site.get("language")) is not str
                or site["language"] not in LANGUAGES or type(site.get("facts")) is not dict
                or site["facts"].keys() != {name}):
            return False
        fact = site["facts"][name]
        if (not _clear(fact) or fact.get("complete") is not True or fact.get("reasons") != []
                or type(fact.get("assumptions")) is not list or not fact["assumptions"]
                or not all(type(a) is str and a for a in fact["assumptions"])
                or type(fact.get("evidence")) is not list or not fact["evidence"]
                or any(not _clear(e) or e.get("file") != path for e in fact["evidence"])):
            return False
        facts.append(fact)
    lang = item["before"]["language"]
    if (lang != item["after"]["language"] or (lang == "sql") != (order == "column")
            or facts[0]["assumptions"] != facts[1]["assumptions"]):
        return False
    if name == "input_influence":
        from .input_influence import CASE_MODELS
        from .review_observations import _influence
        from .review_projection import brief
        raw = item.get("observationDelta")
        delta = brief(raw)
        if (not _clear(raw) or delta["comparison"] != "equal" or raw.get("reasons", []) != []
                or not delta["same"]):
            return False
        models = []
        for side, fact in zip(("before", "after"), facts, strict=True):
            if (fact.get("kind") != "input-influence" or fact.get("status") != "solved"
                    or fact.get("model") not in ("text", "length", "symbol", "structure", *CASE_MODELS)
                    or fact.get("rows") != delta["rows"] or fact.get("reached") != delta["same"]):
                return False
            issue, model = _influence(fact, item[side], path, aligned=True)
            if issue is not None:
                return False
            if order == "position":
                sites = [p["byteOffset"] for p in fact["evidence"] if p.get("role") == "selected read"]
                if sites != [item[side]["byteOffset"]] or len(fact["radices"]) > 8:
                    return False
            models.append((model, fact["comparison"], fact["changesValue"], fact["changesReach"]))
        return models[0] == models[1]
    if name == "boolean_outcomes":
        from .review_boolean import brief as boolean_brief
        delta = item.get("booleanDelta")
        if (not _clear(delta) or boolean_brief(delta)["verdict"] != "equal"
                or delta.get("reason") != "solved" or delta.get("side", False) is not None
                or delta.get("first") is not None):
            return False
        a, b = (_boolean(f, delta["rows"], order == "column") for f in facts)
    else:
        from .review_text import brief as text_brief
        delta = item.get("textDelta")
        if (not _clear(delta) or text_brief(delta)["comparison"] != "equal"
                or delta.get("status") != "solved" or delta["changed"] or delta["added"] or delta["removed"]):
            return False
        size, excluded = delta["inputs"], delta["excluded"]
        if (not _rows(delta["same"], size) or not _rows(excluded, size)
                or sorted(delta["same"] + excluded) != list(range(size))):
            return False
        a, b = (_text(f, size, excluded) for f in facts)
    return a is not None and a == b


def _anchor(item):
    return type(item.get("reasons")) is list and "structural-anchor" in item["reasons"]


def select(report: dict, question: str, *, _changes=None) -> tuple[list[dict], dict]:
    """Suggested navigation links must survive even an equality queue."""
    selected,counts = _select(report,question,_changes)
    if "anchorPairing" not in report or not counts.get("deferred"):
        return selected,counts
    kept = {id(item) for item in selected}
    result = [item for item in report["items"] if id(item) in kept or
              (item.get("needsReview") is not False and _anchor(item))]
    added = len(result)-len(selected)
    if added:
        counts = dict(counts,selected=len(result),deferred=counts["deferred"]-added)
        if "retainedByReason" in counts:
            counts["retainedByReason"] = dict(counts["retainedByReason"],anchor=added)
    return result,counts


def _select(report: dict, question: str, changes=None) -> tuple[list[dict], dict]:
    if type(question) is str and question in INTEGER_CHANGES:
        from .review_integer_change import select_changes
        return select_changes(report,question,changes)
    if question in QUESTIONS:
        from .review_observations import select_observations
        return select_observations(report, question)
    if question == "event-observations":
        from .review_requirements import select_markers
        return select_markers(report)
    if question == "handle-observations":
        from .handle_markers import select_markers
        return select_markers(report)
    if question == "discarded-result":
        from .review_results import select_results
        return select_results(report)
    if question == "call-contexts":
        from .review_routes import select_routes
        return select_routes(report)
    if question in ("argument-inputs", "argument-bounds", "argument-agreement"):
        from .review_inputs import select_inputs
        return select_inputs(report, bounds=question == "argument-bounds", agreement=question == "argument-agreement")
    if type(question) is not str or question not in _QUESTIONS:
        raise ValueError("expected argument-inputs, argument-bounds, argument-agreement, " + ", ".join(REVIEW_QUESTIONS)
                         + ", boolean-change, observation-change or text-change")
    name, alignment, orders = _QUESTIONS[question]
    if question=="text-change" and type(report) is dict and report.get("textAlignment")=="paths":
        name,orders = "argument_language",("paths",)
    if (type(report) is not dict or report.get("mode") != "paired" or report.get("analyses") != [name]
            or report.get("contractApplied") is not True or report.get(alignment) not in orders
            or any(key in report for _,key,_ in _QUESTIONS.values() if key != alignment)
            or type(report.get("items")) is not list or any(type(i) is not dict for i in report["items"])):
        raise ValueError("queue requires a matching aligned paired review with an explicit contract")
    pending = [i for i in report["items"] if i.get("needsReview") is not False]
    selected = pending
    if (type(report.get("schemaVersion")) is int and report["schemaVersion"] == 2
            and _consistent(report, pending)):
        selected = [i for i in pending if not _equal(i, name, report[alignment])]
    return selected, dict(question=question, pending=len(pending), selected=len(selected),
                          deferred=len(pending) - len(selected))
