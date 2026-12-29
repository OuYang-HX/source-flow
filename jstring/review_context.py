"""Local, bounded handoff for the remaining review work. No model calls."""
from __future__ import annotations

import json
from collections.abc import Iterator


def _json(data: dict) -> bytes:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _fact_summary(side: dict) -> dict:
    data = {k: side[k] for k in ("language", "scope", "line", "byteOffset")}
    facts = {}
    for name, fact in side["facts"].items():
        info = {k: fact[k] for k in ("complete", "kind", "complexity", "reachable",
                                      "selectedBlock", "callCount", "referenceCount") if k in fact}
        if fact["reasons"]:
            info["reasons"] = fact["reasons"][:4]
        for key in ("symbols", "blocks", "variables"):
            if key in fact:
                info[key] = len(fact[key])
        if "query" in fact:
            info["statements"] = len(fact["query"]["statements"])
        if fact.get("kind") == "return-sites":
            info["returnSites"] = len(fact.get("sites", []))
        if name in {"aliases", "interproc", "parameters"}:
            calls = fact.get("calls", [])
            info["callCount"] = len(calls)
            if calls:
                info["evidence"] = [[call["file"], call["line"]] for call in calls[:4]]
        if name == "interproc" and "sites" in fact:
            info["callSites"] = len(fact["sites"])
        if name == "parameters" and "parameterCount" in fact:
            for key in ("parameterCount", "valueParameters", "conditionParameters", "unusedParameters"):
                info[key] = fact[key]
        if name == "aliases" and "pairs" in fact:
            must = sum(pair["relation"] == "must" for pair in fact["pairs"])
            info.update(point=fact["point"], mustAlias=must, mayAlias=len(fact["pairs"]) - must,
                        mutations=len(fact["mutations"]), effects=fact["effects"])
        if name in {"state", "constraints", "types"}:
            for field in ("nullness", "basis", "elementKind"):
                if field in fact:
                    info[field] = fact[field]
        if name == "reachability":
            for field in ("scope", "mayReach", "expressionObserved"):
                if field in fact:
                    info[field] = fact[field]
            for field in ("reachedBlocks", "excludedBlocks"):
                info[field] = len(fact.get(field, []))
        if name in {"state", "constraints", "types", "value", "reachability"} and fact.get("evidence"):
            # Deduplicate positions and retain a short, source-free explanation.
            sites = list(dict.fromkeys((s["file"], s["line"], s["role"])
                                       for s in fact["evidence"] if s["role"] != "signature"))
            if sites:
                info["evidence"] = [list(row) for row in sites[:6]]
                if len(sites) > 6:
                    info["moreEvidence"] = True
        if name == "ir":
            info["instructions"] = len(fact.get("instructions", ()))
        if name == "reaching" and fact["complete"]:
            info["definitions"] = len(fact["definitions"])
            info["uses"] = len(fact["uses"])
            info["reachingLines"] = list(dict.fromkeys(
                fact["definitions"][i]["line"] for i in fact["reachingDefinitions"]))[:6]
        if name == "dominance":
            info["controlDependencies"] = len(fact.get("controlDependencies", []))
        facts[name] = info
    data["facts"] = facts
    return data


def _brief(side: dict) -> dict:
    if "facts" in side:
        return _fact_summary(side)
    # Whitelist fields even if the caller enabled values on the full report.
    data = {key: side[key] for key in ("language", "scope", "line", "byteOffset", "kind", "reason")}
    proof = side["explanation"]
    seen = set()
    sites = []
    for step in reversed(proof["steps"]):
        if "file" in step:
            key = step["file"], step["line"]
            if key not in seen:
                sites.append([*key, step["op"]])
                seen.add(key)
    data["evidence"] = sites[:4]
    data["moreEvidence"] = proof["truncated"] or len(sites) > 4
    return data


def context_json(report: dict, *, max_bytes: int = 65536) -> bytes:
    """First page of review items. Check omitted before consuming the result."""
    return next(context_pages(report, max_bytes=max_bytes))


def context_pages(report: dict, *, max_bytes: int = 65536) -> Iterator[bytes]:
    """Emit one JSON document per page. The byte budget includes its final LF."""
    header = {key: report[key] for key in ("schemaVersion", "mode", "base", "head", "summary", "analyses")
              if key in report}
    header.update(sourceErrorCount=len(report["sourceErrors"]),
                  mappingLimitedCount=len(report["mappingLimited"]))
    total = report["summary"]["needsReview"]
    # Reserve space for the largest counts so each item is encoded only once.
    header.update(offset=total, omitted=total)
    capacity = max_bytes - len(_json(header)) - len(b',"items":[]\n')
    if capacity < 0:
        raise ValueError("context byte limit too small for the summary")

    def page() -> bytes:
        header.update(offset=offset, omitted=total - offset - len(rows))
        return _json(header)[:-1] + b',"items":[' + b','.join(rows) + b']}\n'

    offset = used = 0
    rows = []
    for item in report["items"]:
        if not item["needsReview"]:
            continue
        data = {k: item[k] for k in ("file", "ruleId", "capture", "status", "reasons")}
        for name in ("before", "after"):
            if name in item:
                data[name] = _brief(item[name])
        row = _json(data)
        if rows and used + 1 + len(row) > capacity:
            yield page()
            offset += len(rows)
            used, rows = 0, []
        if len(row) > capacity:
            raise ValueError("context byte limit too small for a review item")
        used += len(row) + bool(rows)
        rows.append(row)
    yield page()
