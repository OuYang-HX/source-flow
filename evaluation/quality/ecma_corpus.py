"""Read ESLint no-unreachable test data as syntax, never as executable JS."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

import tree_sitter_javascript
from tree_sitter import Language, Parser


REVISION = "e2772811a8595d161870835ff04822b25a2cdf45"
FIXTURE_HASH = "862b0177bcfcd149bbc15f7dd4545e7ed5ea27b9cbf560e0347714555f36884b"
INVENTORY_HASH = "2e143d4570a4f6bc846940cd47914527a97d0d9fa36325ed7487833ecf29b654"
QUERY_HASH = "ca0876a5292121b4ec1615bb415656c10e4e5eaf1f9bb1d0ea8f43559a7d8692"
FUNCTIONS = {"function_declaration", "function_expression", "arrow_function",
             "generator_function_declaration", "generator_function"}
SIMPLE = {"return_statement", "throw_statement", "break_statement",
          "continue_statement", "expression_statement"}
COORDINATES = {"line", "column", "endLine", "endColumn"}


def serialize(value):
    return json.dumps(value, sort_keys=True, indent=2) + "\n"


def children(node):
    return [child for child in node.named_children if child.type != "comment"]


def properties(node):
    if node.type != "object" or any(pair.type != "pair" for pair in children(node)):
        raise ValueError("expected a static object")
    return {pair.child_by_field_name("key").text.decode(): pair.child_by_field_name("value")
            for pair in children(node)}


def literal(node):
    # Only the literal subset in this fixture. Never interpolate or evaluate.
    if (node.type not in {"string", "template_string"} or b"\\" in node.text
            or any(child.type == "template_substitution" for child in children(node))):
        raise ValueError("expected an unescaped static code string")
    return node.text[1:-1]


def diagnostics(fields):
    errors = fields.get("errors")
    if errors is None or errors.type != "array" or not children(errors):
        raise ValueError("missing errors array")
    result = []
    for error in children(errors):
        data = {name: json.loads(value.text) for name, value in properties(error).items()}
        keys = data.keys() - {"messageId"}
        if (data.get("messageId") != "unreachableCode"
                or keys not in (set(), {"column", "endColumn"}, COORDINATES)
                or any(type(data[k]) is not int or data[k] < 1 for k in keys)):
            raise ValueError("unexpected diagnostic")
        result.append(data)
    return result


def candidates(root, code):
    """Choose statements without access to valid/invalid or to expected ranges."""
    sites = []
    masked = bytearray(code)
    kinds = set()

    def visit(node, inside=False):
        kinds.add(node.type)
        if node.type == "comment":
            masked[node.start_byte:node.end_byte] = bytes(
                b if b in (10, 13) else 32 for b in node.text)
        inside = inside or node.type in FUNCTIONS
        initialized = node.type in {"variable_declaration", "lexical_declaration"} and any(
            child.child_by_field_name("value") for child in node.named_children)
        if inside and (node.type in SIMPLE or initialized):
            sites.append(list(node.byte_range))
        for child in node.named_children:
            visit(child, inside)

    visit(root)
    scope = "function" if kinds & FUNCTIONS else "script"
    if kinds & {"class", "class_declaration"}:
        scope = "class"
    return scope, sites if scope == "function" else [], bytes(masked)


def query_sites(parser, masked, scope, sites):
    # A statement terminated by ASI can include a trailing comment in its byte
    # range. Require the same sites after masking, allowing only trailing space.
    root = parser.parse(masked).root_node
    masked_scope, ranges, _ = candidates(root, masked)
    expected = [[s, s + len(masked[s:e].rstrip())] for s, e in sites]
    if root.has_error or scope != masked_scope or ranges != expected:
        raise ValueError("statement boundaries changed after comment masking")
    return ranges


def extract(raw):
    parser = Parser(Language(tree_sitter_javascript.language()))
    root = parser.parse(raw).root_node
    if root.has_error:
        raise ValueError("cannot parse test file")
    runs = [child for statement in children(root) for child in children(statement)
            if child.type == "call_expression"
            and child.child_by_field_name("function").text == b"ruleTester.run"]
    if len(runs) != 1:
        raise ValueError("expected one top-level RuleTester.run")
    name, _, suite = children(runs[0].child_by_field_name("arguments"))
    groups = properties(suite)
    if literal(name) != b"no-unreachable" or groups.keys() != {"valid", "invalid"}:
        raise ValueError("unexpected RuleTester suite")
    for group, array in groups.items():
        if array.type != "array":
            raise ValueError("expected a static case array")
        for ordinal, entry in enumerate(children(array), 1):
            fields = properties(entry) if entry.type == "object" else {}
            code = literal(fields.get("code", entry))
            body = parser.parse(code).root_node
            if body.has_error:
                raise ValueError(f"cannot parse {group} case {ordinal}")
            scope, sites, masked = candidates(body, code)
            record = dict(group=group, ordinal=ordinal, fixtureLine=entry.start_point.row + 1,
                          scope=scope, sites=sites, sha256=sha256(code).hexdigest(),
                          maskedSha256=sha256(masked).hexdigest(),
                          diagnostics=diagnostics(fields) if group == "invalid" else [])
            yield record, code, masked, query_sites(parser, masked, scope, sites)


def verified(raw):
    if sha256(raw).hexdigest() != FIXTURE_HASH:
        raise ValueError("fixture SHA-256 mismatch")
    cases = list(extract(raw))
    inventory = dict(revision=REVISION, sha256=FIXTURE_HASH, cases=[item[0] for item in cases])
    if sha256(serialize(inventory).encode()).hexdigest() != INVENTORY_HASH:
        raise ValueError("inventory SHA-256 mismatch")
    if sha256(serialize([item[3] for item in cases]).encode()).hexdigest() != QUERY_HASH:
        raise ValueError("query range SHA-256 mismatch")
    return inventory, cases


def byte_offset(code, line, column):
    """ESLint uses 1-based lines and UTF-16 columns, Tree-sitter uses bytes."""
    lines = code.split(b"\n")
    if not 1 <= line <= len(lines):
        raise ValueError("line outside snippet")
    utf16 = lines[line - 1].decode().encode("utf-16-le")
    end = 2 * (column - 1)
    if not 0 <= end <= len(utf16):
        raise ValueError("column outside snippet")
    row_start = sum(len(row) + 1 for row in lines[:line - 1])
    return row_start + len(utf16[:end].decode("utf-16-le").encode())


def observe(view, start, end):
    try:
        result = view.at("case.js", start, end, facts="reachability")
        fact = result["facts"]["reachability"]
        if fact["complete"] is False:
            return dict(outcome="unknown", reasons=fact.get("reasons", []))
        if fact["complete"] is True and isinstance(fact.get("mayReach"), bool):
            return dict(outcome="may-reach" if fact["mayReach"] else "unreachable")
        return dict(outcome="error", reasons=["invalid reachability result"])
    except Exception as exc:
        return dict(outcome="error", reasons=[type(exc).__name__])


def any_unreachable(observations):
    outcomes = {item["outcome"] for item in observations}
    for status in ("error", "unreachable", "unknown", "may-reach"):
        if status in outcomes:
            return status
    return "unscored"


def match_range(diagnostic, code, observations):
    if not observations:
        return "unscored"
    if not COORDINATES.issubset(diagnostic):
        return "case-only"
    start = byte_offset(code, diagnostic["line"], diagnostic["column"])
    end = byte_offset(code, diagnostic["endLine"], diagnostic["endColumn"])
    if end <= start:
        raise ValueError("empty or reversed diagnostic span")
    return any_unreachable(row for row in observations if start <= row["start"] and row["end"] <= end)


def evaluate(cases):
    from jstring import Inspector

    counts = {name: dict.fromkeys(("unreachable", "may-reach", "unknown", "error", "unscored"), 0)
              for name in ("valid", "invalid", "diagnostics", "statements")}
    counts["diagnostics"]["case-only"] = 0
    rows = []
    for case, code, masked, ranges in cases:
        observations = []
        if ranges:
            view = Inspector({"case.js": masked})
            for start, end in ranges:
                result = observe(view, start, end)
                counts["statements"][result["outcome"]] += 1
                observations.append(dict(start=start, end=end, **result))
        outcome = any_unreachable(observations)
        counts[case["group"]][outcome] += 1
        matches = []
        for diagnostic in case["diagnostics"]:
            match = match_range(diagnostic, code, observations)
            counts["diagnostics"][match] += 1
            matches.append(dict(**diagnostic, outcome=match))
        rows.append(dict(case, outcome=outcome, observations=observations, diagnostics=matches))
    return dict(counts=counts, cases=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path, help="pinned no-unreachable.js file")
    parser.add_argument("--inventory", action="store_true", help="verify and list without analysis")
    args = parser.parse_args()
    try:
        inventory, cases = verified(args.fixture.read_bytes())
        report = inventory if args.inventory else dict(
            revision=REVISION, sha256=FIXTURE_HASH, inventorySha256=INVENTORY_HASH,
            querySha256=QUERY_HASH, **evaluate(cases))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(serialize(report), end="")
    return int(not args.inventory and report["counts"]["statements"]["error"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
