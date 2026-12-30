"""Independent classroom expression locator. No truth or type inference."""
from __future__ import annotations

import importlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from tree_sitter import Language, Parser

from evaluation.cwe.grammars import arguments

RULES = Path(__file__).resolve().with_suffix("")
LANG = dict(py="python", java="java", js="javascript", ts="typescript",
            tsx="tsx", ets="arkts", c="c", cpp="cpp", go="go", rs="rust", sql="sql")


def _parser(lang):
    package = "typescript" if lang == "tsx" else lang
    module = importlib.import_module("tree_sitter_" + package)
    factory = "language_" + lang if package == "typescript" else "language"
    return Parser(Language(getattr(module, factory)()))


def _children(node):
    return [child for child in node.named_children if not child.is_extra]


def _only(node):
    children = _children(node)
    return children[0] if len(children) == 1 else None


def _walk(root):
    stack = [root]
    while stack:
        node = stack.pop()
        yield node
        stack.extend(reversed(_children(node)))


def _sql(node):
    parts = _children(node)
    if [x.type for x in parts] != ["select", "from"]:
        return
    select, source = parts
    items = _children(source)
    if [x.type for x in items] not in (["keyword_from", "relation"],
                                       ["keyword_from", "relation", "where"]):
        return
    if not any(x.type == "object_reference" for x in _children(items[1])):
        return
    if any(x.type == "select" and x != select for x in _walk(node)):
        return
    for group in _children(select):
        if group.type == "select_expression":
            term = _only(group)
            if term and term.type == "term":
                value = term.child_by_field_name("value")
                if value and value.type != "all_fields":
                    yield "projection", value
    if len(items) == 3:
        yield "where", items[2].child_by_field_name("predicate")


def _extract(lang, node):
    if node.type == "statement":
        yield from _sql(node)
    elif node.type.startswith("if_"):
        value = node.child_by_field_name("condition")
        if value and value.type == "condition_clause":
            value = value.child_by_field_name("value")
        elif value and lang not in ("python", "rust", "go") and value.type == "parenthesized_expression":
            value = _only(value)
        yield "if", value
    elif node.type.startswith("return_"):
        value = _only(node)
        if value and value.type == "expression_list":
            value = _only(value)
        yield "return", value
    elif node.type == "function_item":
        body = node.child_by_field_name("body")
        values = _children(body) if body else []
        if values and values[-1].type not in ("return_expression", "expression_statement",
                                              "let_declaration", "empty_statement"):
            if not values[-1].type.endswith("_item"):
                yield "tail", values[-1]


def _review(lang, root, anchors):
    first_if = True
    for node in _walk(root):
        key = node.start_byte, node.end_byte
        if node.type in ("if_statement", "if_expression"):
            if not first_if:
                continue
            first_if = False
        if key not in anchors:
            continue
        for role, value in _extract(lang, node):
            if value and node.start_byte <= value.start_byte < value.end_byte <= node.end_byte:
                yield dict(start=value.start_byte, end=value.end_byte, role=role,
                           anchor_start=node.start_byte, anchor_end=node.end_byte,
                           kind=node.type, rule=anchors[key])


def _batch(lang, sources, binary, temp, result):
    parser = _parser(lang)
    paths = {}
    directory = temp / "drawings"
    directory.mkdir()
    for i, (name, text) in enumerate(sources):
        raw = text.encode("utf-8")
        root = parser.parse(raw).root_node
        if root.has_error:
            continue
        path = directory / (str(i) + Path(name).suffix.lower())
        path.write_bytes(raw)
        paths[path.name] = (name, root, raw, {})
    if not paths:
        return
    cmd = [binary, "scan", *arguments(lang, temp), "--rule", str(RULES / (lang + ".yml")),
           "--json=compact", "--no-ignore", "hidden", "drawings"]
    proc = subprocess.run(cmd, cwd=temp, check=True, capture_output=True)
    for match in json.loads(proc.stdout):
        name, root, raw, anchors = paths[Path(match["file"]).name]
        pos = match["range"]["byteOffset"]
        a, b = pos["start"], pos["end"]
        if match["ruleId"] == "drawing-boolean-" + lang and raw[a:b] == match["text"].encode():
            anchors[a, b] = match["ruleId"]
    for name, root, _, anchors in paths.values():
        result[name] = sorted(_review(lang, root, anchors), key=lambda x: (x["start"], x["end"]))


def scan(files: dict[str, str], binary: str) -> dict[str, list[dict]]:
    """Preserve caller keys. Only generated numeric paths enter a fresh working directory."""
    result = {name: [] for name in files}
    groups = {}
    for name, text in files.items():
        lang = LANG.get(Path(name).suffix.lower()[1:])
        if lang:
            groups.setdefault(lang, []).append((name, text))
    executable = str(Path(shutil.which(binary) or binary).resolve())
    for lang, sources in groups.items():
        with tempfile.TemporaryDirectory() as tmp:
            _batch(lang, sources, executable, Path(tmp), result)
    return result
