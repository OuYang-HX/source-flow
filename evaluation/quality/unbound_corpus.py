"""Compare local reads with a fixed Pylint E0601/E0606 functional-test family."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

import tree_sitter_python
from tree_sitter import Language, Parser


REVISION = "98942ba4126a6fe1657bad77027bcc11016d16da"
INPUT_HASH = "2be5f821b04b118b7c6209c90582d65304bccb08d77e70b646fc90e2deffaeaa"
INVENTORY_HASH = "b989eb45b965359be9c998b85fb5b39d283f8da9929166a17a7c684bc65a6d51"
PREFIX = "used_before_assignment"
SUFFIXES = [""] + ["_" + name for name in (
    "488 class_nested_under_function comprehension_homonyms conditional else_continue else_return "
    "except_handler_for_try_with_return issue1081 issue2615 issue4761 issue626 issue85 issue853 "
    "nonlocal postponed_evaluation py310 py311 py312 py37 scoping ternary type_annotations typing"
).split()]
NO_TEXT = {"_488", "_class_nested_under_function", "_comprehension_homonyms",
           "_issue853", "_py311", "_py312"}
FILES = sorted([PREFIX + suffix + ".py" for suffix in SUFFIXES]
               + [PREFIX + suffix + ".txt" for suffix in SUFFIXES if suffix not in NO_TEXT]
               + [PREFIX + suffix + ".rc" for suffix in ("_py310", "_py312")])
MESSAGES = {"used-before-assignment": "E0601", "possibly-used-before-assignment": "E0606"}
SKIP = {"function_definition", "decorated_definition", "class_definition", "lambda", "type",
        "list_comprehension", "set_comprehension", "dictionary_comprehension", "generator_expression",
        "import_statement", "import_from_statement", "case_pattern", "pattern_list",
        "tuple_pattern", "list_pattern"}
TARGET = {"assignment": "left", "augmented_assignment": "left", "for_statement": "left",
          "named_expression": "name"}


def serialize(value):
    return json.dumps(value, indent=2, sort_keys=True) + "\n"


def walk(node, skip=()):
    if node.type not in skip:
        yield node
        for child in node.named_children:
            yield from walk(child, skip)


def position(node):
    return node.start_point.row + 1, node.start_point.column, node.end_point.column


def local_reads(function):
    """Syntax-only comparison sites. Include reads before a local write."""
    body = list(walk(function.child_by_field_name("body"), SKIP))
    bound, outer, skipped = set(), set(), set()
    for node in body:
        if node.type in {"global_statement", "nonlocal_statement"}:
            outer.update(child.text for child in node.named_children)
        target = None
        if node.type in TARGET:
            target = node.child_by_field_name(TARGET[node.type])
        elif node.type == "as_pattern_target":
            target = node.named_child(0)
        if target and target.type == "identifier":
            bound.add(target.text)
            if node.type != "augmented_assignment":
                skipped.add(target)
        if node.type == "attribute":
            skipped.add(node.child_by_field_name("attribute"))
        if node.type == "keyword_argument":
            skipped.add(node.child_by_field_name("name"))
    bound -= outer
    return {position(node) for node in body
            if node.type == "identifier" and node.text in bound and node not in skipped}


def extract(name, raw, expected):
    root = Parser(Language(tree_sitter_python.language())).parse(raw).root_node
    if root.has_error:
        raise ValueError(f"cannot parse {name}")
    masked = bytearray(raw)
    identifiers, annotations, candidates = {}, Counter(), set()
    for node in walk(root):
        if node.type == "function_definition":
            candidates.update(local_reads(node))
        elif node.type == "identifier":
            identifiers[position(node)] = node
        elif node.type == "comment":
            masked[node.start_byte:node.end_byte] = bytes(b if b in (10, 13) else 32 for b in node.text)
            match = re.fullmatch(r"#\s*(?:([+-]\d+):\s*)?\[([^\]]+)\]\s*", node.text.decode())
            if match:
                line = node.start_point.row + 1 + int(match[1] or 0)
                for marker in match[2].split(","):
                    if marker.strip() in MESSAGES:
                        annotations[line, MESSAGES[marker.strip()]] += 1

    # Keep every official label, including reads outside the local control set.
    labels = {}
    for entry in expected.decode().splitlines():
        message, line, column, last, end, _, text, _ = entry.split(":")
        if message not in MESSAGES:
            continue
        key = int(line), int(column), int(end)
        if (key in labels or line != last or key not in identifiers
                or f"'{identifiers[key].text.decode()}'" not in text):
            raise ValueError(f"invalid or duplicate diagnostic in {name}")
        labels[key] = MESSAGES[message]
    if Counter((key[0], value) for key, value in labels.items()) != annotations:
        raise ValueError(f"inline annotations disagree with expected messages in {name}")
    sites = [dict(file=name, line=key[0], column=key[1], endColumn=key[2],
                  span=list(identifiers[key].byte_range), expected=labels.get(key, "silent"))
             for key in sorted(candidates | labels.keys())]
    return bytes(masked), sites


def verified(directory):
    raw = {name: (directory / name).read_bytes() for name in FILES}
    hashes = {name: sha256(data).hexdigest() for name, data in raw.items()}
    if sha256(serialize(hashes).encode()).hexdigest() != INPUT_HASH:
        raise ValueError("input SHA-256 mismatch")
    sources, sites = {}, []
    for name, data in raw.items():
        if name.endswith(".py"):
            expected = raw.get(name.removesuffix(".py") + ".txt", b"")
            sources[name], rows = extract(name, data, expected)
            sites.extend(rows)
    masked = {name: sha256(data).hexdigest() for name, data in sources.items()}
    inventory = dict(revision=REVISION, sha256=hashes, maskedSha256=masked, sites=sites)
    if sha256(serialize(inventory).encode()).hexdigest() != INVENTORY_HASH:
        raise ValueError("inventory SHA-256 mismatch")
    return sources, inventory


def observe(fact, mode, span):
    """Use only selected read IDs at the exact UTF-8 range, including finally copies."""
    selected = fact.get("selectedUses", [])
    uses = [item for item in fact.get("uses", []) if item["id"] in selected]
    paired = (bool(selected) and len(uses) == len(selected)
              and {row["id"] for row in uses} == set(selected)
              and all(row["byteOffset"] == dict(start=span[0], end=span[1]) for row in uses))
    fields = ("id", "byteOffset", "status", "states", "definitelyInitialized",
              "definitelyAssigned", "mayBeUnassigned")
    detail = dict(selectedUses=selected, paired=paired, reasons=fact.get("reasons", []),
                  uses=[{k: row[k] for k in fields if k in row} for row in uses])
    if fact["complete"] is False or any(row.get("complete") is False for row in uses):
        return dict(detail, decision="unknown")
    if fact["complete"] is not True:
        return dict(detail, decision="error")
    if not paired:
        return dict(detail, decision="unmatched")
    if mode == "initialization" and any(row["status"] == "unknown" for row in uses):
        return dict(detail, decision="unknown")
    field = "mayBeUnassigned" if mode == "reaching" else "definitelyInitialized"
    if any(type(row[field]) is not bool for row in uses):
        return dict(detail, decision="unknown")
    warning = (any(row[field] for row in uses) if mode == "reaching"
               else not all(row[field] for row in uses))
    return dict(detail, decision="alert" if warning else "clear")


def evaluate(sources, sites, mode):
    from jstring import Inspector

    counts = {group: dict.fromkeys(("hit", "miss", "unknown", "unmatched", "error"), 0)
              for group in MESSAGES.values()}
    counts["silent"] = dict.fromkeys(("extra", "quiet", "unknown", "unmatched", "error"), 0)
    views, results = {}, []
    for site in sites:
        name, span = site["file"], site["span"]
        try:
            if name not in views:
                views[name] = Inspector({name: sources[name]})
            answer = views[name].at(name, *span, facts=mode)
            result = observe(answer["facts"][mode], mode, span)
        except Exception as exc:
            result = dict(decision="error", paired=False, selectedUses=[], uses=[],
                          reasons=[type(exc).__name__])
        outcome = result["decision"]
        silent = site["expected"] == "silent"
        if outcome == "alert":
            outcome = "extra" if silent else "hit"
        elif outcome == "clear":
            outcome = "quiet" if silent else "miss"
        counts[site["expected"]][outcome] += 1
        results.append(dict(site, outcome=outcome, **result))
    return dict(fact=mode, counts=counts, rows=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="directory of pinned Pylint fixtures")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--inventory", action="store_true", help="verify and list without analysis")
    mode.add_argument("--fact", choices=("reaching", "initialization"))
    args = parser.parse_args()
    try:
        sources, inventory = verified(args.directory)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if args.inventory:
        print(serialize(inventory), end="")
        return 0
    report = evaluate(sources, inventory["sites"], args.fact)
    print(serialize(dict(revision=REVISION, inputSha256=INPUT_HASH,
                         inventorySha256=INVENTORY_HASH, **report)), end="")
    return int(any(row["error"] for row in report["counts"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
