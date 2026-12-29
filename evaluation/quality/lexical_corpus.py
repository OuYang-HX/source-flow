"""Read the pinned Ruff F823 fixture and snapshot, never load them as code."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from time import perf_counter_ns

from tree_sitter import Language, Parser
import tree_sitter_python


REVISION = "5faf72a4d9b50c6e330165685e57fae14ca68b73"
SOURCE = "F823.py"
SNAPSHOT = "ruff_linter__rules__pyflakes__tests__F823_F823.py.snap"
DIGESTS = {
    SOURCE: "a67da255b78afdffebf32e24242d5ae025a3004e619b2a220d47edd20357990b",
    SNAPSHOT: "5f10cf7a73cd459c783700d966d27d9f118cf403be07ab14afd55fcfab6b5311",
    "LICENSE": "3209c0b7fb7257c05b16433728c1e974bac40000fef171b8e9e89f095623c954",
}
FACTS = ("reaching", "initialization", "binding")
POLICY = "F823-function-body-reads-v1"
FROZEN = "fa47a10e4a893831f7fadd5639fd907e3599fa28db86dcd636c9c24cc7a4cc5a"
DIAGNOSTIC = re.compile(
    r"F823\.py:(\d+):(\d+): F823 Local variable \x60([^\x60]+)\x60 referenced before assignment")


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _nodes(root):
    pending = [root]
    while pending:
        node = pending.pop()
        yield node
        pending.extend(reversed(node.named_children))


def _role(identifier):
    """Classify all tokens on syntax alone, including bare augmented targets."""
    node = identifier
    while node.parent is not None:
        parent = node.parent
        kind = parent.type
        if kind == "function_definition":
            if parent.child_by_field_name("body") == node:
                return "read", parent
            return "header", None
        if kind in ("decorator", "parameters", "type"):
            return "header", None
        if kind in ("import_statement", "import_from_statement", "global_statement",
                    "nonlocal_statement", "as_pattern_target"):
            return "declaration", None
        if (kind == "attribute" and parent.child_by_field_name("attribute") == node
                or kind == "keyword_argument" and parent.child_by_field_name("name") == node):
            return "label", None
        if (kind in ("assignment", "for_statement") and parent.child_by_field_name("left") == node
                and node.type in ("identifier", "pattern_list", "tuple_pattern", "list_pattern")):
            return "write", None
        node = parent
    return "outside", None


def _warnings(source, snapshot):
    lines = source.decode("utf-8").splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line.encode()))
    spans = set()
    for header in snapshot.decode("utf-8").splitlines():
        if not re.match(r"^\S+\.py:\d+:\d+:", header):
            continue
        match = DIAGNOSTIC.fullmatch(header)
        if match is None:
            raise ValueError("unexpected upstream diagnostic")
        line, column = int(match[1]), int(match[2])
        if not 1 <= line <= len(lines) or not 1 <= column <= len(lines[line - 1]):
            raise ValueError("diagnostic outside fixture")
        start = offsets[line - 1] + len(lines[line - 1][:column - 1].encode())
        name = match[3].encode()
        span = start, start + len(name)
        if source[slice(*span)] != name or span in spans:
            raise ValueError("mismatched or duplicate diagnostic")
        spans.add(span)
    if not spans:
        raise ValueError("no upstream labels")
    return spans


def inventory(source, snapshot):
    root = Parser(Language(tree_sitter_python.language())).parse(source).root_node
    if root.has_error:
        raise ValueError("source parse error")
    lines = source.splitlines()
    records, roles, functions = [], Counter(), []
    for node in _nodes(root):
        if node.type == "function_definition":
            functions.append(_digest(node.text))
        if node.type != "identifier":
            continue
        role, owner = _role(node)
        roles[role] += 1
        if owner is None:
            continue
        line = node.start_point.row + 1
        records.append({"span": list(node.byte_range), "line": line,
                        "function": list(owner.byte_range), "functionHash": _digest(owner.text),
                        "lineHash": _digest(lines[line - 1].strip())})
    # Resolve labels only after constructing the candidate list.
    warnings = _warnings(source, snapshot)
    positions = {tuple(row["span"]) for row in records}
    if len(positions) != len(records) or not warnings <= positions:
        raise ValueError("not every diagnostic maps to exactly one identifier read")
    for row in records:
        row["reference"] = "warning" if tuple(row["span"]) in warnings else "silent"
    marked = [row for row in records if row["reference"] == "warning"]
    result = {
        "policy": POLICY, "revision": REVISION, "source": _digest(source), "snapshot": _digest(snapshot),
        "identifiers": sum(roles.values()), "roles": roles, "functions": len(functions),
        "distinctFunctions": len(set(functions)), "warnings": len(marked),
        "distinctWarningFunctions": len({row["functionHash"] for row in marked}),
        "distinctWarningLines": len({row["lineHash"] for row in marked}),
        "silent": len(records) - len(marked), "positions": records,
    }
    result["sha256"] = _digest(json.dumps(result, sort_keys=True, separators=(",", ":")).encode())
    return result


def load_fixture(directory):
    files = {}
    for name, digest in DIGESTS.items():
        data = (directory / name).read_bytes()
        if _digest(data) != digest:
            raise ValueError(f"digest mismatch for {name}")
        files[name] = data
    manifest = inventory(files[SOURCE], files[SNAPSHOT])
    if manifest["sha256"] != FROZEN:
        raise ValueError("frozen reference or input positions changed")
    return files[SOURCE], manifest


def _same(offset, position):
    return (offset.get("start"), offset.get("end")) == tuple(position)


def classify(answer, fact, position):
    """Judge the public answer at one span without access to the reference."""
    if not _same(answer["byteOffset"], position):
        raise ValueError("incorrect selection")
    row = answer["facts"][fact]
    if row.get("complete") is not True or row.get("reasons") != []:
        return "unknown", "incomplete"
    if fact == "binding":
        if not _same(row.get("byteOffset", {}), position):
            return "unknown", "no exact binding"
        status = row.get("status")
        if status in ("missing", "mixed"):
            return "review", status
        if status == "assigned":
            return "assigned", status
        return "unknown", "no binding decision"

    ids = set(row.get("selectedUses", []))
    uses = [u for u in row.get("uses", []) if u["id"] in ids]
    if not ids or len(ids) != len(uses) or not all(_same(u["byteOffset"], position) for u in uses):
        return "unknown", "no exact selected read"
    if fact == "reaching":
        flags = [u.get("mayBeUnassigned") for u in uses]
        if any(type(f) is not bool for f in flags):
            return "unknown", "no reaching decision"
        if any(flags):
            return "review", "may be unassigned"
        if not all(u.get("definitions") for u in uses):
            return "unknown", "no reaching definitions"
        return "assigned", "defined"
    if fact != "initialization":
        raise ValueError(fact)
    flags = [u.get("definitelyInitialized") for u in uses]
    if any(type(f) is not bool for f in flags) or any(u.get("reasons") for u in uses):
        return "unknown", "no initialization decision"
    return ("assigned", "initialized") if all(flags) else ("review", "may lack initialization")


def evaluate(source, manifest):
    from jstring import Inspector

    reports = {}
    for fact in FACTS:
        outcomes = {"warning": Counter(), "silent": Counter()}
        first = repeat = 0
        predictions = []
        for entry in manifest["positions"]:
            position = entry["span"]
            try:
                start = perf_counter_ns()
                inspector = Inspector({SOURCE: source})
                answer = inspector.at(SOURCE, *position, facts=fact)
                middle = perf_counter_ns()
                replay = inspector.at(SOURCE, *position, facts=fact)
                end = perf_counter_ns()
                first += middle - start
                repeat += end - middle
                if answer != replay:
                    raise ValueError("changed on repeat")
                decision, reason = classify(answer, fact, position)
            except Exception as exc:
                decision, reason = "error", f"{type(exc).__name__}: {exc}"
            predictions.append({"span": position, "decision": decision, "reason": reason})
        for prediction, entry in zip(predictions, manifest["positions"], strict=True):
            outcomes[entry["reference"]][prediction["decision"]] += 1
        reports[fact] = {"outcomes": outcomes, "predictions": predictions,
                         "firstMs": first / 1e6, "repeatMs": repeat / 1e6}
    return {"manifest": manifest, "reports": reports}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--manifest-only", action="store_true")
    args = parser.parse_args()
    data, reference = load_fixture(args.directory)
    print(json.dumps(reference if args.manifest_only else evaluate(data, reference),
                     sort_keys=True, indent=2))
