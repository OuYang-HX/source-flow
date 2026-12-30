"""Compare a fresh record or sequence with one caller-specified role mapping."""

from __future__ import annotations

from dataclasses import dataclass, replace
import re

from tree_sitter import Node

from .direct_calls import parameters
from .guard_values import expect
from .object_syntax import _key
from .predicate_table import _kinds, _name
from .predicates import parts
from .structure import position

_MAX_WORK = 8192
_SAFE = (1 << 53) - 1
_LIMIT = "field mapping budget exceeded"
_POLICY = "expected distinct closed fields with independent safe integer intervals"
_FUNCTION = "expected one isolated single-record function"
_BINDING = "expected unique, earlier, immutable local bindings"
_DATA = "expected an integer, declared record field or local copy"
_SHAPE = "expected a fresh aggregate with distinct literal keys or dense ordered entries"
_TS = {"typescript", "tsx"}


@dataclass(frozen=True, slots=True, repr=False)
class FieldMappingContract:
    """Rows in semantic role order, each (source key, destination key or index, low, high)."""

    file: str
    node: Node
    fields: tuple[tuple[str, str | int, int, int], ...]


def _label(key):
    return (
        type(key) is str
        and 1 <= len(key) <= 63
        and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", key) is not None
        and key not in {"constructor", "prototype"}
    )


def validate_fields(rows):
    """The names here belong to the explicit policy, never to the displayed proof."""
    expect(type(rows) is tuple and 1 <= len(rows) <= 8, _POLICY)
    sources, targets = set(), set()
    for item in rows:
        expect(type(item) is tuple and len(item) == 4, _POLICY)
        source, target, lo, hi = item
        expect(
            _label(source)
            and (_label(target) or type(target) is int and 0 <= target < len(rows))
            and type(lo) is type(hi) is int
            and -_SAFE <= lo <= hi <= _SAFE
            and source not in sources
            and target not in targets,
            _POLICY,
        )
        sources.add(source)
        targets.add(target)
    expect(len({type(t) for t in targets}) == 1, _POLICY)


def _literal_key(node, lang):
    expect(node.type == "string" or lang != "python" and node.type == "property_identifier", _SHAPE)
    key = _key(node, lang, field=True)
    if lang == "python" and key is not None:
        expect(key.startswith("s:"), _SHAPE)
        key = key[2:]
    expect(_label(key), _SHAPE)
    return key


def _separated(items, separators):
    """Require an item between every separator. A single trailing separator is harmless."""
    expect(all(t.type in separators if i % 2 else t.is_named for i, t in enumerate(items)), _SHAPE)
    return items[::2]


def _typed_parameter(param, sources):
    fields = parts(param)
    expect(_kinds(fields) == ["identifier", "type_annotation"], _FUNCTION)
    annotation = parts(fields[1])
    expect(_kinds(annotation) == [":", "object_type"], _FUNCTION)
    body = parts(annotation[1])
    expect(body and body[0].type == "{" and body[-1].type == "}", _FUNCTION)
    actual = set()
    for entry in _separated(body[1:-1], {",", ";"}):
        sig = parts(entry)
        expect(
            entry.type == "property_signature"
            and _kinds(sig) == ["property_identifier", "type_annotation"],
            _FUNCTION,
        )
        desc = parts(sig[1])
        key = _literal_key(sig[0], "typescript")
        expect(
            _kinds(desc) == [":", "predefined_type"] and desc[1].text == b"number" and key not in actual,
            _FUNCTION,
        )
        actual.add(key)
    expect(actual == sources, "declared input and source schema differ")


def _header(node, lang, sources):
    py = lang == "python"
    frame = parts(node)
    syntax = (
        ["def", "identifier", "parameters", ":", "block"]
        if py
        else ["function", "identifier", "formal_parameters", "statement_block"]
    )
    expect(
        node.type == ("function_definition" if py else "function_declaration") and _kinds(frame) == syntax,
        _FUNCTION,
    )
    formals = parts(frame[2])
    expected = "required_parameter" if lang in _TS else "identifier"
    expect(_kinds(formals) == ["(", expected, ")"], _FUNCTION)
    if lang in _TS:
        _typed_parameter(formals[1], sources)
    slots = parameters(node, lang)
    expect(len(slots) == 1, _FUNCTION)
    block = parts(frame[-1])
    if not py:
        expect(block and block[0].type == "{" and block[-1].type == "}", _FUNCTION)
        block = block[1:-1]
    expect(block and block[-1].type == "return_statement", _FUNCTION)
    expect(len(block) <= 13, _LIMIT)
    ret = parts(block[-1])
    expect(
        len(ret) == (2 if py else 3)
        and ret[0].type == "return"
        and (py or ret[-1].type == ";")
        and ret[0].end_point.row == ret[1].start_point.row,
        _SHAPE,
    )
    return frame[1], slots[0], block[:-1], ret[1]


def _local(statement, lang):
    tokens = parts(statement)
    if lang == "python":
        expect(statement.type == "expression_statement" and _kinds(tokens) == ["assignment"], _BINDING)
        assignment = tokens[0]
    else:
        expect(
            statement.type == "lexical_declaration"
            and _kinds(tokens) == ["const", "variable_declarator", ";"],
            _BINDING,
        )
        assignment = tokens[1]
    fields = parts(assignment)
    expect(len(fields) == 3 and fields[0].type == "identifier" and fields[1].type == "=", _BINDING)
    return fields[0], fields[2]


@dataclass(frozen=True, slots=True)
class _Term:
    # No origin denotes the one input record. All other terms denote scalar integers.
    source: int | None = None
    constant: int | None = None
    origin: Node | None = None
    via: tuple[tuple[Node, Node], ...] = ()


class _Query:
    def __init__(self, limit):
        self.limit = limit
        self.work = 0
        self.values = {}

    def charge(self, n=1):
        expect(n <= self.limit - self.work, _LIMIT)
        self.work += n

    def prepare(self, flow, file, node, unit, c):
        expect(type(self.limit) is int and 0 < self.limit <= _MAX_WORK, _LIMIT)
        expect(
            type(c) is FieldMappingContract
            and isinstance(node, Node)
            and isinstance(c.node, Node)
            and c.node == node
            and type(file) is type(c.file) is str
            and 0 < len(file) <= 512
            and file == c.file,
            "expected a field contract at the exact function",
        )
        validate_fields(c.fields)
        ev = flow.ev
        lang, root = ev.language_of(file), ev.root_of(file)
        expect(
            lang in _TS | {"python", "javascript"}
            and root
            and len(ev._roots) == 1
            and not ev._errors
            and not root.has_error
            and unit
            and unit.node == node
            and unit.lang == lang,
            _FUNCTION,
        )
        data = ev._data[file]
        expect(len(data) <= 16384 and root.descendant_count <= 1200, _LIMIT)
        self.charge(root.descendant_count + len(c.fields))
        expect(
            parts(root) == [node]
            and ev.exact_node(file, *node.byte_range) == node
            and not any(
                k in data for k in (b"\\", b"\0", b"\r", b"\x1a", b"\xe2\x80\xa8", b"\xe2\x80\xa9")
            ),
            _FUNCTION,
        )
        self.sources = {row[0]: i for i, row in enumerate(c.fields)}
        self.lang = lang
        fn, slot, body, literal = _header(node, lang, self.sources.keys())
        self.bindings = unit.bindings
        expect(
            not self.bindings.issues
            and not self.bindings.external_writes()
            and self.bindings.declaration(slot) == slot
            and self.bindings.unchanged_parameter(slot),
            _BINDING,
        )
        names = {_name(slot, lang), _name(fn, lang)}
        expect(len(names) == 2, _BINDING)
        self.values[slot] = _Term()
        for stmt in body:
            decl, value = _local(stmt, lang)
            spelling = _name(decl, lang)
            expect(spelling not in names and self.bindings.declaration(decl) == decl, _BINDING)
            term = self.read(value)
            self.charge(1 + len(term.via))
            self.values[decl] = replace(term, via=term.via + ((decl, value),))
            names.add(spelling)
        return slot, literal

    def lookup(self, node):
        expect(node.type == "identifier", _DATA)
        _name(node, self.lang)
        decl = self.bindings.declaration(node)
        expect(decl in self.values and decl.end_byte <= node.start_byte, _BINDING)
        return self.values[decl]

    def read(self, node):
        self.charge()
        if node.type == "identifier":
            return self.lookup(node)
        py = self.lang == "python"
        if node.type in {"integer", "number", "unary_operator", "unary_expression"}:
            raw = node.text
            expect(len(raw) <= 17 and re.fullmatch(rb"0|-?[1-9][0-9]{0,15}", raw), _DATA)
            n = int(raw)
            expect(abs(n) <= _SAFE, _DATA)
            return _Term(constant=n, origin=node)
        fields = parts(node)
        if node.type == ("subscript" if py else "subscript_expression"):
            expect(_kinds(fields) == ["identifier", "[", "string", "]"], _DATA)
        else:
            expect(
                not py
                and node.type == "member_expression"
                and _kinds(fields) == ["identifier", ".", "property_identifier"],
                _DATA,
            )
        base = self.lookup(fields[0])
        key = _literal_key(fields[2], self.lang)
        expect(base.origin is None and key in self.sources, _DATA)
        return _Term(source=self.sources[key], origin=node, via=base.via)

    def extract(self, literal, targets, record):
        py = self.lang == "python"
        if record:
            expect(literal.type == ("dictionary" if py else "object"), _SHAPE)
            opening, closing = "{", "}"
        elif py and literal.type == "tuple":
            opening, closing = "(", ")"
        else:
            expect(literal.type == ("list" if py else "array"), _SHAPE)
            opening, closing = "[", "]"
        terms = parts(literal)
        expect(terms and terms[0].type == opening and terms[-1].type == closing, _SHAPE)
        members = _separated(terms[1:-1], {","})
        expect(len(members) <= 8, _LIMIT)
        rows, seen = [], set()
        for i, entry in enumerate(members):
            key = None
            if record:
                fields = parts(entry)
                expect(entry.type == "pair" and len(fields) == 3 and fields[1].type == ":", _SHAPE)
                key, value = fields[0], fields[2]
                name = _literal_key(key, self.lang)
                expect(name not in seen, "repeated output key")
                seen.add(name)
                target = targets.get(name)
            else:
                value = entry
                target = targets.get(i)
            term = self.read(value)
            expect(term.origin is not None, _DATA)
            self.charge(1 + len(term.via))
            rows.append(
                dict(
                    index=i,
                    target=target,
                    source=term.source,
                    constant=term.constant,
                    key=position(key) if key is not None else None,
                    value=position(value),
                    origin=position(term.origin),
                    via=[dict(declaration=position(d), value=position(v)) for d, v in term.via],
                )
            )
        return rows


def _compare(rows, roles):
    """Find the first disproof without expanding the product.

    For two different roles, equality at both lower endpoints can be broken
    by moving either nonconstant coordinate one step. The later coordinate
    gives the lexicographically earlier input. A literal has no coordinate.
    """
    low = [r[2] for r in roles]
    where = {r["target"]: r["index"] for r in rows if r["target"] is not None}
    missing = [i for i in range(len(roles)) if i not in where]
    surplus = next((r["index"] for r in rows if r["target"] is None), None)

    def value(i, point):
        source = rows[i]["source"]
        return point[source] if source is not None else rows[i]["constant"]

    def witness(cause, point, t, i):
        return dict(
            cause=cause,
            inputs=point,
            target=t,
            field=i,
            expected=point[t] if t is not None else None,
            actual=value(i, point) if i is not None else None,
        )

    failures = []
    for i, row in enumerate(rows):
        t, s = row["target"], row["source"]
        if t is None:
            row["preservation"] = "extra"
        elif s == t:
            row["preservation"] = "same-role"
        else:
            point = low.copy()
            if point[t] == value(i, point):
                free = [j for j in (s, t) if j is not None and low[j] < roles[j][3]]
                if not free:
                    row["preservation"] = "equal-values"
                    continue
                point[max(free)] += 1
            row["preservation"] = "different"
            failures.append((point, t, i))
    if missing:
        first = witness("missing", low, missing[0], None)
    elif surplus is not None:
        first = witness("extra", low, None, surplus)
    elif failures:
        first = witness("value", *min(failures))
    else:
        first = None
    return missing, first


def _assumptions(lang):
    conditions = [
        "one isolated well-formed conversion on a closed input and output schema",
        "independent integer intervals in contract order with every combination admissible",
        "equal mathematical integer values by output key or zero-based position",
    ]
    if lang == "python":
        conditions.append(
            "ordinary Python dict of exact str keys and int values excluding bool and subclasses"
        )
    else:
        conditions.append(
            "ordinary ECMAScript own data properties with safe integer values and no hooks or proxies"
        )
        if lang in _TS:
            conditions.append("standard TypeScript type erasure and compatible primitive runtime values")
    return conditions


def describe(
    flow, file, node, unit, *, contract: FieldMappingContract | None = None, max_work: int = _MAX_WORK
):
    """One caller-defined field correspondence, with no input execution or external lookup."""
    scope = dict(kind="field-mapping", **(position(node) if isinstance(node, Node) else {}))
    query = _Query(max_work)
    try:
        slot, literal = query.prepare(flow, file, node, unit, contract)
        roles = contract.fields
        targets = {r[1]: i for i, r in enumerate(roles)}
        record = type(roles[0][1]) is str
        rows = query.extract(literal, targets, record)
        query.charge(len(roles) * (len(rows) + 1))
        missing, witness = _compare(rows, roles)
    except (ValueError, RecursionError, OverflowError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) else _LIMIT
        return dict(
            scope,
            complete=False,
            reasons=[reason],
            assumptions=[],
            comparison="unknown",
            parameter=None,
            expression=None,
            shape=None,
            fields=[],
            missing=[],
            witness=None,
            work=query.work,
        )
    return dict(
        scope,
        complete=True,
        reasons=[],
        assumptions=_assumptions(query.lang),
        comparison="equivalent" if witness is None else "different",
        parameter=position(slot),
        expression=position(literal),
        shape="record" if record else "sequence",
        fields=rows,
        missing=missing,
        witness=witness,
        work=query.work,
    )
