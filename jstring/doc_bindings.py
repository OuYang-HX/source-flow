"""Local documentation spans and optional value-parameter tag bindings."""
from __future__ import annotations

import re

from tree_sitter import Node

from .direct_calls import Unresolved, parameters
from .model import children
from .structure import position


_PROFILE = {
    "java": ("method_declaration", "javadoc-21"),
    "python": ("function_definition", "python-docstring"),
    "javascript": ("function_declaration", "jsdoc"),
    "typescript": ("function_declaration", "jsdoc"),
    "tsx": ("function_declaration", "jsdoc"),
    "arkts": ("function_declaration", "jsdoc"),
    "go": ("function_declaration", "go-doc"),
    "rust": ("function_item", "rust-outer"),
    "c": ("function_definition", "doxygen"),
    "cpp": ("function_definition", "doxygen"),
}
_TAGGED = {"javadoc-21", "jsdoc", "doxygen"}
_COMMENTS = {"comment", "line_comment", "block_comment"}
_LIMIT = "documentation query limit exceeded"
_SHAPE = "expected a supported function declaration"
_COMPLEX = "unsupported documentation or parameter tag syntax"
_DIRECTIVE = re.compile(rb"//(?:line |extern |export |[a-z0-9]+:[a-z0-9]|\s*\+build\b)")
_REDIRECT = re.compile(rb"[@\\](?:file|fn|class|typedef|callback|name|namespace|module|memberof|page|group|defgroup)\b")
_LITERAL = re.compile(rb"""(?i)^([a-z]*)(\"\"\"|'''|\"|')""")
_SPACE = b" \t\f\r"


class _Unknown(ValueError):
    pass


def _need(condition, reason=_SHAPE):
    if not condition:
        raise _Unknown(reason)


def _at(file, node):
    return dict(file=file, **position(node))


def _site(file, row, start, end):
    return dict(file=file, line=row, byteOffset=dict(start=start, end=end))


def _select(flow, file, node, unit, lang, profile):
    ev = flow.ev
    _need(lang in _PROFILE and isinstance(node, Node) and node.type == _PROFILE[lang][0]
          and getattr(unit, "node", None) == node and unit.lang == lang)
    root = ev.root_of(file)
    _need(root and not root.has_error, "missing or invalid documentation snapshot")
    data = ev._data[file]
    _need(root.descendant_count <= 8192 and len(data) <= 65536, _LIMIT)
    _need(ev.exact_node(file, *node.byte_range) == node, "selection outside this snapshot")
    _need(not re.search(rb"\r(?!\n)", data) and b"\0" not in data, "unsupported line boundaries")
    parent = node.parent
    _need(parent)
    if profile == "javadoc-21":
        _need(parent.type in {"class_body", "interface_body"})
    elif profile == "jsdoc":
        _need(b"\xe2\x80\xa8" not in data and b"\xe2\x80\xa9" not in data, "unsupported line boundaries")
        if parent.type == "export_statement":
            _need([n.type for n in parent.children] in (["export", node.type], ["export", "default", node.type]))
            node = parent
        _need(node.parent == root)
    elif profile == "doxygen":
        _need(parent == root and not any(n.type.startswith("preproc_") for n in root.named_children)
              and not re.search(rb"\\[ \t]*\r?\n|\?\?|%:", data), "preprocessing outside local documentation")
    elif profile != "python-docstring":
        _need(parent == root)
    return data, node


def _python(file, node):
    body = node.child_by_field_name("body")
    _need(body)
    items = children(body)
    _need(items)
    first = items[0]
    if first.type != "expression_statement":
        return [], None
    parts = [p for p in first.children if not p.is_extra]
    if len(parts) != 1:
        return [], None
    value = parts[0]
    for _ in range(8):
        if value.type != "parenthesized_expression":
            break
        parts = [p for p in value.children if not p.is_extra]
        _need(len(parts) == 3 and parts[0].type == "(" and parts[-1].type == ")")
        value = parts[1]
    _need(value.type != "parenthesized_expression", _LIMIT)
    if value.type not in {"string", "concatenated_string"}:
        return [], None
    _need(value.end_byte - value.start_byte <= 8192 and value.end_point.row - value.start_point.row < 128, _LIMIT)
    strings = children(value) if value.type == "concatenated_string" else [value]
    _need(0 < len(strings) <= 32, _LIMIT)
    empty = True
    for item in strings:
        raw = item.text
        match = _LITERAL.match(raw)
        _need(item.type == "string" and match, "unsupported Python string syntax")
        prefix = match[1].lower()
        if prefix in {b"f", b"rf", b"fr", b"b", b"rb", b"br"}:
            return [], None
        content = raw[match.end():-len(match[2])]
        _need(prefix in {b"", b"u", b"r"} and (prefix == b"r" or b"\\" not in content),
              "unsupported Python string prefix or escape")
        empty = empty and not content.decode().strip()
    return [_at(file, value)], empty


def _end(comment):
    # Some grammars include CR or the complete line ending in a line node.
    return comment.start_byte + len(comment.text.rstrip(b"\r\n"))


def _gap(data, comment, anchor):
    gap = data[_end(comment):anchor.start_byte]
    _need(not gap.strip(_SPACE + b"\n"), "non-whitespace between comment and declaration")
    return gap.count(b"\n")


def _leading(data, comment):
    start = data.rfind(b"\n", 0, comment.start_byte) + 1
    return not data[start:comment.start_byte].strip(_SPACE)


def _previous(anchor):
    node = anchor.prev_sibling
    for _ in range(32):
        if node is None or node.type not in _COMMENTS:
            break
        yield node
        node = node.prev_sibling
    _need(not node or node.type not in _COMMENTS, _LIMIT)
    if anchor.type == "function_item":
        _need(not node or node.type != "attribute_item", "unconfirmed Rust outer attributes")


def _go(data, node):
    result = []
    for comment in _previous(node):
        if _gap(data, comment, node) != 1:
            break
        if not _leading(data, comment):
            prior = comment.prev_sibling
            _need(not prior or prior.type not in _COMMENTS or _gap(data, prior, comment) != 0,
                  "multiple comments on one Go source line")
            break
        _need(not _DIRECTIVE.match(comment.text), "Go directive in comment group")
        result.append(comment)
        node = comment
    return result[::-1]


def _rust(node):
    # Outer doc attributes survive whitespace and ordinary comments. Inner
    # attributes in the function body can also concern this declaration.
    body = node.child_by_field_name("body")
    _need(body and not any(c.type == "inner_attribute_item" or
                           c.type in _COMMENTS and any(x.type == "inner_doc_comment_marker" for x in c.named_children)
                           for c in body.named_children), "unconfirmed Rust inner attributes")
    result = []
    for comment in reversed(list(_previous(node))):
        markers = {n.type for n in comment.named_children}
        if "inner_doc_comment_marker" in markers:
            _need(not result, "Rust inner marker following an outer marker")
        if "outer_doc_comment_marker" in markers:
            result.append(comment)
    return result


def _signature_docs(node):
    # Exclude documentation inside modifiers or the signature itself. In
    # particular Doxygen permits inline parameter descriptions there.
    body = node.child_by_field_name("body")
    pending = [n for n in node.named_children if n != body]
    while pending:
        current = pending.pop()
        if current.type in _COMMENTS:
            if current.text.startswith((b"/**", b"/*!", b"///", b"//!")):
                return True
        else:
            pending.extend(current.named_children)
    return False


def _java(data, node):
    _need(not _signature_docs(node), "documentation inside the Java signature")
    previous = list(_previous(node))
    docs = [c for c in previous if c.text.startswith(b"/**")]
    if not docs:
        return []
    _need(len(docs) == 1 and docs[0] == previous[0], "ambiguous Javadoc precedence")
    _gap(data, docs[0], node)
    return docs


def _style(raw, profile):
    if profile == "doxygen":
        if raw.startswith((b"///<", b"//!<", b"/**<", b"/*!<", b"////")):
            return None
        if raw.startswith((b"///", b"//!")):
            return "line"
        if raw.startswith(b"/*!"):
            return "block"
    if raw.startswith(b"/**") and not raw.startswith(b"/***"):
        return "block"
    return None


def _adjacent(data, node, profile):
    result = []
    for comment in _previous(node):
        style = _style(comment.text, profile)
        if not style or _gap(data, comment, node) > 1:
            break
        _need(_leading(data, comment), "ambiguous trailing documentation")
        _need(not result or style == "line" and _style(result[0].text, profile) == "line",
              "multiple documentation blocks")
        result.append(comment)
        node = comment
    return result[::-1]


def _content(file, comments, profile):
    _need(sum(c.end_byte - c.start_byte for c in comments) <= 8192, _LIMIT)
    sites, lines = [], []
    for comment in comments:
        row = comment.start_point.row + 1
        end = _end(comment)
        sites.append(_site(file, row, comment.start_byte, end))
        raw = comment.text.rstrip(b"\r\n")
        block = raw.startswith(b"/*")
        prefix = 2 if profile == "go-doc" else 3
        _need(len(raw) >= prefix + 2 * block, "ambiguous comment delimiters")
        body = raw[prefix:-2] if block else raw[prefix:]
        offset = comment.start_byte + prefix
        for i, line in enumerate(body.split(b"\n")):
            _need(len(lines) < 128, _LIMIT)
            text = line.lstrip(_SPACE)
            if block and profile in _TAGGED:
                text = text.lstrip(b"*").lstrip(_SPACE)
            if profile in {"jsdoc", "doxygen"}:
                _need(not _REDIRECT.search(text), "documentation may target another declaration")
            lines.append((text.rstrip(_SPACE), row + i, offset + len(line) - len(text)))
            offset += len(line) + 1
    return sites, lines


def _identifier(raw, profile):
    text = raw.decode()
    extra = "_" if profile == "doxygen" else "_$"
    _need(0 < len(raw) <= 256 and (text[0].isalpha() or text[0] in extra)
          and all(ch.isalnum() or ch in extra for ch in text), _COMPLEX)


def _tag(text, profile):
    _need(not any(mark in text.lower() for mark in (b"\x60", b"~~~", b"<pre", b"<code")), _COMPLEX)
    if b"@" not in text and b"\\" not in text:
        return None
    command = re.match(rb"([@\\])([a-z]+)(?=[ \t\[]|$)", text)
    _need(command and (command[1] == b"@" or profile == "doxygen"), _COMPLEX)
    rest = text[command.end():].lstrip(_SPACE)
    _need(b"@" not in rest and b"\\" not in rest, _COMPLEX)
    if command[2] != b"param":
        _need(command[2] in {b"return", b"returns", b"throws", b"brief"}, _COMPLEX)
        return None
    if profile == "jsdoc" and rest.startswith(b"{"):
        hint = re.match(rb"\{[A-Za-z_$][A-Za-z0-9_$]*\}[ \t]+", rest)
        _need(hint, _COMPLEX)
        rest = rest[hint.end():]
    if profile == "doxygen" and rest.startswith(b"["):
        direction = re.match(rb"\[(?:in|out|in,out)\][ \t]+", rest)
        _need(direction, _COMPLEX)
        rest = rest[direction.end():]
    _need(rest, _COMPLEX)
    spelling = rest.split(None, 1)[0]
    _identifier(spelling, profile)
    _need(not rest[len(spelling):].lstrip(_SPACE).startswith(b","), _COMPLEX)
    return spelling, len(text) - len(rest)


def _unchecked(reason=None):
    return dict(status="unknown" if reason else "not-applicable", reasons=[reason] if reason else [],
                formals=[], tags=[], missing=[], duplicate=[], unmatched=[])


def _bind(file, node, lang, profile, lines):
    if profile != "javadoc-21" and _signature_docs(node):
        return _unchecked("inline signature documentation outside the parameter-tag profile")
    try:
        slots = parameters(node, lang)
    except Unresolved:
        return _unchecked("expected simple named value parameters")
    for slot in slots:
        _identifier(slot.text, profile)
    lookup = {slot.text: i for i, slot in enumerate(slots)}
    seen, tags, duplicate, unmatched = set(), [], [], []
    for text, row, offset in lines:
        parsed = _tag(text, profile)
        if parsed is None:
            continue
        _need(len(tags) < 64, _LIMIT)
        name, delta = parsed
        start = offset + delta
        if name in seen:
            duplicate.append(len(tags))
        if name not in lookup:
            unmatched.append(len(tags))
        seen.add(name)
        tags.append(dict(site=_site(file, row, start, start + len(name)), index=lookup.get(name)))
    return dict(status="checked", reasons=[], formals=[_at(file, s) for s in slots], tags=tags,
                missing=[i for name, i in lookup.items() if name not in seen], duplicate=duplicate, unmatched=unmatched)


def describe(flow, file, node, unit):
    """Locate direct documentation under the stated language or format profile."""
    location = position(node) if isinstance(node, Node) else dict(line=None, byteOffset=None)
    valid_file = type(file) is str and 0 < len(file) <= 512
    lang = flow.ev.language_of(file) if valid_file else None
    profile = _PROFILE[lang][1] if lang in _PROFILE else None
    declaration = _at(file, node) if valid_file and isinstance(node, Node) else None
    result = dict(kind="doc-bindings", **location, format=profile, declaration=declaration)
    try:
        data, anchor = _select(flow, file, node, unit, lang, profile)
        binding = _unchecked()
        if profile == "python-docstring":
            docs, empty = _python(file, node)
        else:
            if profile == "go-doc":
                comments = _go(data, node)
            elif profile == "rust-outer":
                comments = _rust(node)
            elif profile == "javadoc-21":
                comments = _java(data, node)
            else:
                comments = _adjacent(data, anchor, profile)
            docs, lines = _content(file, comments, profile)
            empty = not any(text.decode().strip() for text, _, _ in lines) if docs else None
            if docs and profile in _TAGGED:
                try:
                    binding = _bind(file, node, lang, profile, lines)
                except _Unknown as exc:
                    binding = _unchecked(str(exc))
    except _Unknown as exc:
        return dict(result, complete=False, status="unknown", reasons=[str(exc)], assumptions=[],
                    documentation=[], empty=None, parameters=_unchecked(str(exc)))
    assumptions = ["local source only, excluding inherited and generated documentation",
                   "UTF-8 source under the " + profile + " profile"]
    if profile in {"jsdoc", "doxygen"}:
        assumptions.append("one adjacent leading documentation group with no blank line")
    if binding["status"] == "checked":
        assumptions.append("literal local parameter tags compared with written value parameter names")
    return dict(result, complete=not binding["reasons"], status="attached" if docs else "absent",
                documentation=docs, empty=empty, parameters=binding, reasons=binding["reasons"].copy(),
                assumptions=assumptions)
