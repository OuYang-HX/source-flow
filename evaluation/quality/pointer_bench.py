"""Offline source-only comparison of PointerBench's may-alias assertions."""

import argparse
import json
import re
from collections import Counter
from hashlib import sha256
from pathlib import Path

import tree_sitter_java
from tree_sitter import Language, Parser


REVISION = "4541c31ae2c5406c9cd4eba0caa9ecd05cf0ae01"
INPUT_HASH = "12761ce79c90427e1b42c8c1b94bd2e7132f4498f6ce0022a4e77eb271b4899d"
INVENTORY_HASH = "0c92d7a6fd6883dcddff6705af61dee8f7a92cd98451c3c13ac759078d852809"
GROUPS = {
    "basic": ("Branching1 Interprocedural1 Interprocedural2 Loops1 Loops2 Parameter1 Parameter2 "
              "Recursion1 ReturnValue1 ReturnValue2 ReturnValue3 SimpleAlias1"),
    "benchmark/internal": "Benchmark",
    "benchmark/objects": "A B G H I N P Q",
    "collections": "Array1 List1 List2 Map1 Set1",
    "cornerCases": ("AccessPath1 ContextSensitivity1 ContextSensitivity2 ContextSensitivity3 "
                    "FieldSensitivity1 FieldSensitivity2 FlowSensitivity1 ObjectSensitivity1 "
                    "ObjectSensitivity2 StrongUpdate1 StrongUpdate2"),
    "generalJava": "Exception1 Exception2 Interface1 Null1 Null2 OuterClass1 StaticVariables1 SuperClasses1",
}
FILES = sorted(f"src/{group}/{name}.java" for group, names in GROUPS.items() for name in names.split())
HELPERS = {name for name in FILES if name.startswith("src/benchmark/")}
RECORD = re.compile(
    r"(allocId:\d+|NULLALLOC),mayAlias:\[([^\]]*)\],notMayAlias:\[([^\]]*)\],"
    r"mustAlias:\[([^\]]*)\],notMustAlias:\[([^\]]*)\]"
)


def serialize(value):
    return json.dumps(value, sort_keys=True, indent=2) + "\n"


def hashes(files):
    return {name: sha256(raw).hexdigest() for name, raw in files.items()}


def walk(node):
    yield node
    for child in node.named_children:
        yield from walk(child)


def literal(node, masked):
    if node.type == "binary_expression" and node.child_by_field_name("operator").text == b"+":
        return (literal(node.child_by_field_name("left"), masked)
                + literal(node.child_by_field_name("right"), masked))
    if node.type != "string_literal" or b"\\" in node.text:
        raise ValueError("expected plain Java string literals")
    masked[node.start_byte+1:node.end_byte-1] = b" " * (node.end_byte - node.start_byte - 2)
    return node.text[1:-1].decode()


def primitives(call):
    method = call
    while method and method.type != "method_declaration":
        method = method.parent
    if not method:
        raise ValueError("test call outside a method")
    names = set()
    for node in walk(method):
        if node.type not in {"local_variable_declaration", "formal_parameter"}:
            continue
        if node.child_by_field_name("type").type in {"integral_type", "floating_point_type", "boolean_type"}:
            for item in [node, *node.named_children]:
                if item.type in {"formal_parameter", "variable_declarator"}:
                    names.add(item.child_by_field_name("name").text.decode())
    return names


def labels(target, oracle, primitive):
    """Union over allocation sites. A positive may label wins across sites."""
    oracle = "".join(oracle.split())
    if not (oracle.startswith("{") and oracle.endswith("}")):
        raise ValueError("invalid allocation records")
    may, negative, must = set(), set(), set()
    null = False
    for record in oracle[1:-1].split("},{"):
        match = RECORD.fullmatch(record)
        if not match:
            raise ValueError("invalid alias annotation")
        site, positive, absent, definite, _ = match.groups()
        null |= site == "NULLALLOC"
        for values, text in ((may, positive), (negative, absent), (must, definite)):
            if text:
                values.update(text.split(","))
    negative -= may
    peers = []
    for peer in sorted(may | negative):
        if peer == target:
            scope = "self"
        elif null:
            scope = "null"
        elif peer in must and peer in negative:
            scope = "conflict"
        elif "." in peer or "." in target:
            scope = "path"
        elif {peer, target} & primitive:
            scope = "primitive"
        else:
            scope = "local"
        peers.append(dict(peer=peer, expected="alias" if peer in may else "distinct", scope=scope))
    return peers


def extract(name, raw):
    root = Parser(Language(tree_sitter_java.language())).parse(raw).root_node
    if root.has_error:
        raise ValueError(f"cannot parse {name}")
    masked = bytearray(raw)
    cases = []
    for node in walk(root):
        if node.type in {"line_comment", "block_comment"}:
            masked[node.start_byte:node.end_byte] = bytes(b if b in (10, 13) else 32 for b in node.text)
        if node.type != "method_invocation":
            continue
        receiver = node.child_by_field_name("object")
        if (not receiver or receiver.text != b"Benchmark"
                or node.child_by_field_name("name").text != b"test"):
            continue
        first, second = node.child_by_field_name("arguments").named_children
        target = literal(first, masked)
        peers = labels(target, literal(second, masked), primitives(node))
        cases.append(dict(file=name, target=target, peers=peers, line=node.start_point.row + 1,
                          span=list(node.byte_range)))
    if not masked.isascii():
        raise ValueError(f"unexpected non-ASCII code in {name}")
    return bytes(masked), cases


def verified(directory):
    raw = {name: (directory / name).read_bytes() for name in FILES}
    digests = hashes(raw)
    if sha256(serialize(digests).encode()).hexdigest() != INPUT_HASH:
        raise ValueError("input SHA-256 mismatch")
    files, cases = {}, []
    for name, data in raw.items():
        files[name], rows = extract(name, data)
        cases.extend(rows)
    inventory = dict(revision=REVISION, sha256=digests, maskedSha256=hashes(files), cases=cases)
    if sha256(serialize(inventory).encode()).hexdigest() != INVENTORY_HASH:
        raise ValueError("inventory SHA-256 mismatch")
    return files, inventory


def compare(fact, target, peer):
    if fact["complete"] is False:
        return "unknown", fact.get("reasons", [])
    if fact["complete"] is not True or fact.get("point") != "after-statement":
        return "unknown", ["no after-statement snapshot"]
    pair = []
    for name in (target, peer):
        visible = [v for v in fact["variables"] if v["visible"] and v["name"] == name]
        if len(visible) != 1:
            return "unmatched", ["no unique visible declaration"]
        pair.append(visible[0])
    if any(v["unknown"] or v["other"] or not v["objects"] for v in pair):
        return "unknown", ["incomplete object identity"]
    ids = {v["id"] for v in pair}
    for relation in fact["pairs"]:
        if {relation["left"], relation["right"]} == ids:
            if relation["relation"] not in {"may", "must"}:
                return "error", ["invalid pair relation"]
            return "alias", [relation["relation"]]
    if set(pair[0]["objects"]).isdisjoint(pair[1]["objects"]):
        return "distinct", []
    return "unknown", ["overlapping objects without an explicit pair"]


def evaluate(files, cases):
    from jstring import Inspector

    support = {name: data for name, data in files.items() if name in HELPERS}
    counts = {group: dict.fromkeys(("alias", "distinct", "unmatched", "unknown", "error"), 0)
              for group in ("alias", "distinct")}
    excluded = Counter()
    results = []
    for case in cases:
        name = case["file"]
        queried = any(row["scope"] == "local" for row in case["peers"])
        failure = None
        if queried:
            try:
                view = Inspector({name: files[name], **support})
                fact = view.at(name, *case["span"], facts="aliases")["facts"]["aliases"]
            except Exception as exc:
                failure = type(exc).__name__
        peers = []
        for row in case["peers"]:
            if row["scope"] != "local":
                outcome, reasons = "inapplicable", [row["scope"]]
                excluded[row["scope"]] += 1
            else:
                try:
                    outcome, reasons = (("error", [failure]) if failure else
                                        compare(fact, case["target"], row["peer"]))
                except (KeyError, TypeError) as exc:
                    outcome, reasons = "error", [type(exc).__name__]
                counts[row["expected"]][outcome] += 1
            peers.append(dict(row, outcome=outcome, reasons=reasons))
        results.append(dict(case, queried=queried, peers=peers))
    return dict(counts=counts, inapplicable=dict(excluded), cases=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="parent of the pinned src directory")
    parser.add_argument("--inventory", action="store_true", help="verify and list without analysis")
    args = parser.parse_args()
    try:
        files, inventory = verified(args.directory)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if args.inventory:
        print(serialize(inventory), end="")
        return 0
    report = evaluate(files, inventory["cases"])
    print(serialize(dict(revision=REVISION, inputSha256=INPUT_HASH,
                         inventorySha256=INVENTORY_HASH, **report)), end="")
    return int(any(row["error"] for row in report["counts"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
