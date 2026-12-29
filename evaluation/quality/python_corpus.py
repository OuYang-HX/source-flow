"""Offline, position-by-position comparison with Pylint's W0101 functional test."""

import argparse
import hashlib
import json
from pathlib import Path

import tree_sitter_python
from tree_sitter import Language, Parser


REVISION = "98942ba4126a6fe1657bad77027bcc11016d16da"
SOURCE = "unreachable.py"
EXPECTED = "unreachable.txt"
HASHES = {
    SOURCE: "199de0075a75c2f567710334449fc7f7bcac569219a7f84c161eb0d9a596cadd",
    EXPECTED: "43d89a75c29dd0ad1c9071cab827bc2b133e466b6db6d2e067e71f1bd4c5b83e",
}
STATEMENTS = {
    "expression_statement", "return_statement", "raise_statement",
    "break_statement", "continue_statement", "pass_statement",
}
OUTCOMES = ("unreachable", "may-reach", "unknown", "error", "untested")


def read_verified(directory: Path, name: str) -> bytes:
    data = (directory / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != HASHES[name]:
        raise ValueError(f"SHA-256 mismatch for {name}")
    return data


def labels(expected: bytes) -> dict:
    """Read this fixture's single-line, unconditional diagnostic spans."""
    result = {}
    for row in expected.decode().splitlines():
        symbol, line, column, last, end, _, _, confidence = row.split(":")
        key = int(line), int(column), int(end)
        if (symbol != "unreachable" or line != last or key in result
                or confidence not in {"HIGH", "INFERENCE"}):
            raise ValueError("unexpected or duplicate W0101 diagnostic")
        result[key] = confidence
    if not result:
        raise ValueError("empty W0101 oracle")
    return result


def candidates(source: bytes):
    """Enumerate by syntax before consulting the expected diagnostics."""
    root = Parser(Language(tree_sitter_python.language())).parse(source).root_node
    if root.has_error:
        raise ValueError("invalid Python fixture")
    masked = bytearray(source)
    sites = {}
    annotations = []

    def visit(node, in_function=False):
        line = node.start_point.row + 1
        if node.type == "comment":
            if node.text == b"# [unreachable]":
                annotations.append(line)
            masked[node.start_byte:node.end_byte] = b" " * (node.end_byte - node.start_byte)
            return
        if node.type in {"function_definition", "class_definition"}:
            in_function = node.type == "function_definition"
        if (in_function and node.type in STATEMENTS and node.parent.type == "block"
                and node.start_point.row == node.end_point.row):
            string_only = (node.type == "expression_statement" and node.named_child_count == 1
                           and node.named_child(0).type in {"string", "concatenated_string"})
            if not string_only:
                key = line, node.start_point.column, node.end_point.column
                sites[key] = node.byte_range
        for child in node.named_children:
            visit(child, in_function)

    visit(root)
    return bytes(masked), sites, annotations


def observe(view, start, end):
    if view is None:
        return "untested", []
    try:
        result = view.at(SOURCE, start, end, facts="reachability")
        fact = result["facts"]["reachability"]
        if fact["complete"] is False:
            return "unknown", fact.get("reasons", [])
        if fact["complete"] is True and isinstance(fact.get("mayReach"), bool):
            return ("may-reach" if fact["mayReach"] else "unreachable"), []
        return "error", ["invalid reachability result"]
    except Exception as exc:
        # Isolate individual queries and give the whole run a non-zero exit code.
        return "error", [type(exc).__name__]


def evaluate(source: bytes, expected: bytes, *, inventory=False):
    masked, sites, annotated = candidates(source)
    warnings = labels(expected)
    if sorted(annotated) != sorted(line for line, _, _ in warnings):
        raise ValueError("diagnostics disagree with inline annotations")
    if warnings.keys() - sites.keys():
        raise ValueError("diagnostic outside the enumerated statement spans")
    view = None
    if not inventory:
        from jstring import Inspector
        view = Inspector({SOURCE: masked})
    counts = {key: dict.fromkeys(OUTCOMES, 0) for key in ("warning", "silent")}
    rows = []
    for key, span in sorted(sites.items()):
        line, column, end = key
        expectation = "warning" if key in warnings else "silent"
        outcome, reasons = observe(view, *span)
        counts[expectation][outcome] += 1
        rows.append(dict(line=line, column=column, endColumn=end,
                         expected=expectation, confidence=warnings.get(key),
                         outcome=outcome, reasons=reasons))
    return dict(maskedSha256=hashlib.sha256(masked).hexdigest(), counts=counts, rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="contains unreachable.py and unreachable.txt")
    parser.add_argument("--inventory", action="store_true", help="verify and enumerate without analysis")
    args = parser.parse_args()
    try:
        source = read_verified(args.directory, SOURCE)
        expected = read_verified(args.directory, EXPECTED)
        report = evaluate(source, expected, inventory=args.inventory)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(dict(revision=REVISION, sha256=HASHES, **report), sort_keys=True, indent=2))
    return int(any(group["error"] for group in report["counts"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
