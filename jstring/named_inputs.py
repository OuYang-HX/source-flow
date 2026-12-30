"""Explicit key requirements on one small call, independent of value types.

Compare the names written at the collector or outer object boundary. A Python
duplicate can prevent binding even when the written-name policy allows it.
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass

from tree_sitter import Node

from .argument_slots import _module as _script_module
from .arguments import _at
from .arity import _target
from .call_binding import _actuals, _declarations, _formals, _literal, _module_check, _one
from .direct_calls import Unresolved, _require, arguments, parameters
from .model import children
from .object_syntax import _key, unwrap
from .predicates import parts
from .structure import enclosing


@dataclass(frozen=True, slots=True, repr=False)
class NamedInputContract:
    """Exact name and parameter anchors. Keys are (name, required) pairs."""
    file: str
    node: Node
    target: Node
    parameter: Node
    keys: tuple[tuple[str, bool], ...]
    closed: bool
    unique: bool


@dataclass(frozen=True, slots=True, repr=False)
class _Entry:
    name: str
    key: Node
    value: Node


@dataclass(frozen=True, slots=True, repr=False)
class _Shape:
    target: Node
    stage: str
    entries: tuple[_Entry, ...]
    collapsed: tuple[Node, ...]


_LANGUAGES = {"javascript", "typescript", "tsx", "python"}
_ANCHOR = "expected this declaration, parameter and call in the same snapshot"
_KEY = "expected a supported literal key"
_LIMIT = "named input limit exceeded"


def _name_ok(name):
    return type(name) is str and len(name) <= 128 and "\0" not in name and len(name.encode()) <= 128


def _check(ev, file, node, unit, contract):
    c = contract
    _require(type(c) is NamedInputContract and type(file) is str and len(file) <= 1024
             and type(c.file) is str and c.file == file and unit and unit.lang in _LANGUAGES
             and ev.language_of(file) == unit.lang and ev.files() == (file,)
             and isinstance(node, Node) and isinstance(c.node, Node) and node == c.node
             and all(isinstance(p, Node) and ev.exact_node(file, *p.byte_range) == p
                     for p in (node, c.target, c.parameter)) and enclosing(node) == unit.node, _ANCHOR)
    _require(type(c.keys) is tuple and len(c.keys) <= 32 and type(c.unique) is bool and type(c.closed) is bool
             and all(type(k) is tuple and len(k) == 2 and _name_ok(k[0]) and type(k[1]) is bool for k in c.keys)
             and len(dict(c.keys)) == len(c.keys), "expected distinct names and explicit boolean policies")


def _python(target, parameter, node):
    formals = _formals(target.child_by_field_name("parameters"))
    _require(len(formals) == 1 and formals[0].kind == "var-keyword" and formals[0].site == parameter,
             "expected a sole keyword collector")
    args = node.child_by_field_name("arguments")
    _, positional, actuals, replaced, stage = _actuals(args)
    _require(not positional and all(p.type in {"dictionary_splat", "keyword_argument"} for p in children(args)),
             "expected only keyword and mapping inputs")
    entries = [_Entry(a.name, a.key, a.value) for a in actuals]
    # call_binding retains the last definition of each key in each dictionary.
    # Recover omitted sites without reimplementing normalization or expansion.
    dropped = []
    if replaced:
        retained = {a.key for a in actuals}
        for arg in children(args):
            if arg.type == "dictionary_splat":
                for pair in children(_literal(_one(arg), "dictionary")):
                    key = pair.child_by_field_name("key")
                    if key not in retained:
                        dropped.append(key)
        _require(len(dropped) == replaced, "uncertain mapping overwrites")
    return stage, entries, dropped


def _property(member, lang):
    short = member.type == "shorthand_property_identifier"
    _require(short or member.type == "pair", "expected ordinary data properties")
    key = member if short else member.child_by_field_name("key")
    value = member if short else member.child_by_field_name("value")
    _require(key and value, _KEY)
    computed = key.type == "computed_property_name"
    if computed:
        key = _one(key)
    name = _key(key, lang, field=not computed)
    _require(_name_ok(name) and (computed or short or name != "__proto__"), _KEY)
    return _Entry(name, key, value)


def _object(site, lang):
    """Expand plain literals. A nested literal exports only its last writes."""
    dropped = []
    used = 0

    def visit(node, depth):
        nonlocal used
        node = unwrap(node)
        _require(depth <= 6 and node.type == "object", "expected a bounded literal object")
        tokens = parts(node)
        _require(tokens and tokens[0].type == "{" and tokens[-1].type == "}"
                 and all(t.type == "," if i % 2 else t.is_named for i, t in enumerate(tokens[1:-1])),
                 "expected comma-separated properties")
        entries = []
        for member in children(node):
            used += 1
            _require(used <= 64, _LIMIT)
            if member.type == "spread_element":
                entries.extend(visit(_one(member), depth+1))
            else:
                entries.append(_property(member, lang))
        if depth == 0:
            return entries
        final = {}
        for item in entries:
            if item.name in final:
                dropped.append(final[item.name].key)
            final[item.name] = item
        return list(final.values())

    entries = visit(site, 0)
    return "object", entries, dropped


def _shape(flow, file, node, unit, parameter):
    root, lang = flow.ev.root_of(file), unit.lang
    _require(root and not root.has_error and root.end_byte <= 131072 and root.descendant_count <= 4096
             and node.descendant_count <= 512, "expected a small complete source tree")
    py = lang == "python"
    _require(node.type == ("call" if py else "call_expression"), "expected a direct call")
    _module_check(flow.resolver, root, _declarations if py else _script_module)
    family = "typescript" if lang == "tsx" else lang
    target = _target(flow.resolver, file, node, root, unit, family)
    if py:
        _require(unit.node != root or target.end_byte <= node.start_byte, "uncertain declaration order")
        stage, entries, collapsed = _python(target, parameter, node)
    else:
        formals, actuals = parameters(target, lang), arguments(node, lang)
        _require(parameter in formals, _ANCHOR)
        index = formals.index(parameter)
        _require(index < len(actuals), "literal object argument missing")
        stage, entries, collapsed = _object(actuals[index], lang)
    _require(len(entries) + len(collapsed) <= 64 and all(_name_ok(e.name) for e in entries), _LIMIT)
    # Source ordering is only for stable evidence indices, not enumeration order.
    return _Shape(target.child_by_field_name("name"), stage,
                  tuple(sorted(entries, key=lambda x: x.key.start_byte)),
                  tuple(sorted(collapsed, key=lambda k: k.start_byte)))


def _compare(shape, c):
    _require(shape.target == c.target, _ANCHOR)
    schema = {name: i for i, (name, _) in enumerate(c.keys)}
    groups, entries, unsupported = {}, [], []
    for i, item in enumerate(shape.entries):
        groups.setdefault(item.name, []).append(i)
        if c.closed and item.name not in schema:
            unsupported.append(i)
        entries.append(dict(index=i, keyIndex=schema.get(item.name),
                            key=_at(c.file, item.key), value=_at(c.file, item.value)))
    missing = [i for i, (name, required) in enumerate(c.keys) if required and name not in groups]
    duplicates = [g for g in groups.values() if len(g) > 1]
    restricted = [g.copy() for g in duplicates] if c.unique else []
    status = "violated" if missing or unsupported or restricted else "satisfied"
    comparison = dict(status=status, missing=missing, unsupported=unsupported,
                      duplicates=restricted, closed=c.closed, unique=c.unique)
    effective = None if shape.stage in {"syntax", "expansion"} else sorted(g[-1] for g in groups.values())
    assumptions = ["written input names only, independent of value types, reachability and compiler acceptance",
                   "ordinary direct resolution to the indicated declaration with unchanged bindings"]
    if shape.stage == "object":
        assumptions.append("ordinary ECMAScript object definitions and literal spread under normal evaluation")
    else:
        assumptions.append("Python 3 identifier normalization and ordinary dictionaries")
        if shape.stage != "syntax":
            assumptions.append("argument expressions complete normally before binding")
    return dict(kind="named-inputs", complete=True, reasons=[], assumptions=assumptions,
                call=_at(c.file, c.node), target=_at(c.file, c.target), parameter=_at(c.file, c.parameter),
                stage=shape.stage, entries=entries, duplicates=duplicates, effective=effective,
                collapsed=[_at(c.file, k) for k in shape.collapsed], comparison=comparison)


def describe(flow, file, node, unit, *, contract: NamedInputContract | None = None):
    """Cache source evidence only. A fresh contract never reuses a comparison."""
    try:
        _check(flow.ev, file, node, unit, contract)
        if not hasattr(flow, "_named_inputs"):
            flow._named_inputs = OrderedDict()
        cache = flow._named_inputs
        key = file, node, contract.parameter
        if key not in cache:
            try:
                entry = _shape(flow, file, node, unit, contract.parameter)
            except Unresolved as exc:
                entry = str(exc)
            if len(cache) >= 32:
                cache.popitem(last=False)
            cache[key] = entry
        cache.move_to_end(key)
        shape = cache[key]
        if isinstance(shape, str):
            raise Unresolved(shape)
        return _compare(shape, contract)
    except Unresolved as exc:
        reason = str(exc)
    except (ValueError, RecursionError):
        reason = "unsupported input or binding"
    return dict(kind="named-inputs", complete=False, reasons=[reason], assumptions=[],
                call=None, target=None, parameter=None, stage="unknown", entries=[],
                collapsed=[], duplicates=[], effective=None, comparison=None)
