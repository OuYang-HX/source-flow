"""Read pinned Test262 source as inert bytes. See test262_values.md."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from tree_sitter import Language, Parser
import tree_sitter_javascript

REVISION = "3bdf15a6e251c469fea90cc613486b84272785a7"
MANIFEST = "53ce8ae84c1883702f64c4d4b401d65fe29510500a8d8b8d6b80e94fac8135ea"
LABELS = "439da35b9e29a30f1ac10008d5486b8abe81a1192b9941c64fda2cccf1123c3f"
OPS = dict(zip(
    "bitwise-and bitwise-or bitwise-xor bitwise-not left-shift right-shift unsigned-right-shift".split(),
    (b"&", b"|", b"^", b"~", b"<<", b">>", b">>>"),
    strict=True,
))
JS = Language(tree_sitter_javascript.language())


def _children(node):
    return [c for c in node.named_children if c.type != "comment"]


def _unwrap(node):
    while node.type == "parenthesized_expression":
        node, = _children(node)
    return node


def _operator(node):
    op = node.child_by_field_name("operator")
    return op.text if op else None


def _pair(stmt):
    if stmt.type == "if_statement":
        test = _unwrap(stmt.child_by_field_name("condition"))
        body = stmt.child_by_field_name("consequence")
        if body.type == "statement_block":
            parts = _children(body)
            if len(parts) != 1:
                return None
            body = parts[0]
        if (test.type == "binary_expression" and _operator(test) == b"!=="
                and body.type == "throw_statement" and not stmt.child_by_field_name("alternative")):
            return test.child_by_field_name("left"), test.child_by_field_name("right")
    elif stmt.type == "expression_statement":
        call, = _children(stmt)
        if call.type == "call_expression" and call.child_by_field_name("function").text == b"assert.sameValue":
            args = _children(call.child_by_field_name("arguments"))
            if len(args) in (2, 3):
                return args[0], args[1]
    return None


def _integer(node):
    node = _unwrap(node)
    negative = node.type == "unary_expression" and _operator(node) == b"-"
    if negative:
        node = _unwrap(node.child_by_field_name("argument"))
    if node.type != "number" or not re.fullmatch(rb"0|[1-9][0-9]{0,9}", node.text):
        return None
    value = int(node.text)
    if negative and not value:  # preserve SameValue's signed-zero distinction by abstaining
        return None
    return -value if negative else value


def _bigint(node):
    return ((node.type == "number" and node.text.endswith(b"n"))
            or (node.type == "identifier" and node.text == b"BigInt")
            or any(_bigint(c) for c in node.named_children))


def _scan(file, raw):
    raw.decode("utf-8")
    root = Parser(JS).parse(raw).root_node
    if root.has_error:
        raise ValueError(f"invalid script {file}")
    directory = file.split("/")[0]
    split = "held" if int(sha256(file.encode()).hexdigest(), 16) % 5 == 0 else "calibration"
    cases = []
    excluded = Counter()
    candidates = 0
    for stmt in _children(root):
        if stmt.type == "expression_statement":
            expr, = _children(stmt)
            if expr.type != "call_expression" or expr.child_by_field_name("function").text != b"assert.sameValue":
                continue
        elif stmt.type != "if_statement":
            continue
        candidates += 1
        pair = _pair(stmt)
        if not pair:
            excluded["unsupported_assertion"] += 1
            continue
        actual, label = map(_unwrap, pair)
        if _bigint(actual) or _bigint(label):
            excluded["bigint"] += 1
        elif actual.type not in ("binary_expression", "unary_expression") or _operator(actual) != OPS[directory]:
            excluded["no_direct_directory_operator"] += 1
        elif (expected := _integer(label)) is None:
            excluded["unsupported_label"] += 1
        else:
            cases.append(dict(file=file, start=actual.start_byte, end=actual.end_byte,
                              expected=expected, split=split))
    row = dict(file=file, path=file, sha256=sha256(raw).hexdigest(), split=split,
               candidates=candidates, accepted=len(cases), excluded=dict(excluded))
    if not cases:
        row["reason"] = "all_candidates_excluded" if candidates else "no_top_level_candidate"
    return row, cases


def load(root: Path) -> dict:
    sources = {p.relative_to(root).as_posix(): p.read_bytes()
               for name in sorted(OPS) for p in sorted((root / name).rglob("*.js"))}
    manifest = "".join(f"{sha256(raw).hexdigest()}  {file}\n" for file, raw in sorted(sources.items()))
    if sha256(manifest.encode()).hexdigest() != MANIFEST:
        raise ValueError("Test262 manifest mismatch")
    files, cases = [], []
    for file, raw in sorted(sources.items()):
        row, records = _scan(file, raw)
        files.append(row)
        cases.extend(records)
    digest = sha256(json.dumps(cases, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    if digest != LABELS:
        raise ValueError(f"Test262 label mismatch {digest}")
    return dict(files=files, cases=cases, manifest_sha256=MANIFEST, labels_sha256=digest)
