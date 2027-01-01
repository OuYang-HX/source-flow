"""Defer a discarded-result question only for nonempty, wholly void call inventories."""
from .review_inputs import _site
from .review_questions import select_question
from .review_queue import _clear


def _local(point, path):
    return (_clear(point) and point.keys()=={"line", "byteOffset"}
            and _site(dict(point, file=path)))


def _check(fact, side, path):
    if fact.get("group") != "snapshot-results" or side["language"] != "java":
        return "unverified", None
    selected = fact.get("site")
    if (not _local(selected, path) or not _site(dict(file=path, line=side.get("line"),
            byteOffset=side.get("byteOffset"))) or selected["byteOffset"] != side["byteOffset"]
            or selected["line"] != side["line"]):
        return "unverified", None
    events = fact.get("events")
    if type(events) is not list or not 1 <= len(events) <= 256:
        return "unverified", None
    cursor, end = (selected["byteOffset"][k] for k in ("start", "end"))
    for event in events:
        if not _clear(event):
            return "unverified", None
        if event.get("tag") == "discardedValue":
            return "value", None
        if event.get("tag") == "unknownResult":
            return "unknown", None
        point, support = event.get("site"), event.get("support")
        if (event.keys() != {"tag","site","support"} or event.get("tag") != "voidCall"
                or not _local(point, path) or point["line"] < selected["line"]
                or point["byteOffset"]["start"] < cursor or point["byteOffset"]["end"] > end
                or type(support) is not list or not 1 <= len(support) <= 16):
            return "unverified", None
        cursor = point["byteOffset"]["end"]
        locations = set()
        for site in support:
            if (not _site(site) or site.get("shape") != "void" or
                    site["byteOffset"]["end"] - site["byteOffset"]["start"] != 4):
                return "unverified", None
            locations.add((site["file"], site["byteOffset"]["start"]))
        if len(locations) != len(support):
            return "unverified", None
    totals = fact.get("counts")
    if (type(totals) is not dict or type(totals.get("voidCall")) is not int
            or totals != {"voidCall":len(events)}):
        return "unverified", None
    return None, fact["group"]


def select_results(report):
    return select_question(report, "routine_profile", "discarded-result", _check)
