"""Positional slots of a bounded script call and an optional explicit requirement.

Track both the original written argument and each expanded element. This
does not check assignment types, compiler acceptance or global reachability.
"""
from __future__ import annotations

from collections import OrderedDict
from copy import deepcopy
from dataclasses import dataclass
import re
from typing import NamedTuple

from tree_sitter import Node

from .arguments import _at
from .arity import _identifier, _target, _web_formals
from .call_binding import _module_check, _one
from .direct_calls import Unresolved, _require, parameters
from .model import children
from .predicates import parts
from .representation import _DECIMAL
from .structure import enclosing


@dataclass(frozen=True, slots=True, repr=False)
class SlotContract:
    """Require an inclusive count interval and non-undefined inputs at named slots."""
    file: str
    node: Node
    target: Node
    required: tuple[Node, ...]
    minimum: int
    maximum: int | None


_WEB = {"javascript", "typescript", "tsx", "arkts"}
_SAFE = (1 << 53) - 1
_LIGHT = {"number", "string", "true", "false", "null"}
_TYPES = {b"number", b"boolean", b"string"}
_LIMIT = "argument slot limit exceeded"
_PARAM = "expected an ordinary positional parameter"
_DYNAMIC = "unconfirmed argument expansion or effects"
_RESTRICTED = frozenset("""
    await break case catch class const continue debugger default delete do else enum export extends
    false finally for function if import in instanceof new null return super switch this throw true
    try typeof var void while with yield let static implements interface package private protected
    public arguments eval
""".split())
_RADIX = {b"0x": rb"[0-9a-fA-F](?:_?[0-9a-fA-F])*", b"0b": rb"[01](?:_?[01])*", b"0o": rb"[0-7](?:_?[0-7])*"}


class _Formal(NamedTuple):
    site: Node
    kind: str
    default: Node | None


class _Cell(NamedTuple):
    site: Node
    undefined: bool | None
    hole: bool = False


class _Value(NamedTuple):
    undefined: bool | None
    cells: tuple[_Cell, ...] | None = None


def _number(node):
    # Only a spelling check. No rounding or integer value is needed.
    _require(node.end_byte - node.start_byte <= 128, "numeric spelling limit exceeded")
    raw = node.text.removesuffix(b"n")
    radix = _RADIX.get(raw[:2].lower())
    if radix:
        return re.fullmatch(radix, raw[2:])
    if re.search(rb"(?<![0-9])_|_(?![0-9])", raw) or re.match(rb"0_?[0-9]", raw):
        return False
    clean = raw.replace(b"_", b"").decode("ascii")
    return clean.isdigit() if node.text.endswith(b"n") else _DECIMAL.fullmatch(clean)


def _separated(node):
    # Elisions are allowed only in arrays. Tree-sitter can parse call
    # commas without corresponding values and omit them from named_children.
    tokens = parts(node)
    _require(tokens and tokens[0].type == "(" and tokens[-1].type == ")", _DYNAMIC)
    for i, part in enumerate(tokens[1:-1]):
        _require(part.type == "," if i % 2 else part.is_named, "expected comma-separated items")


def _module(root):
    """Bounded declaration checks shared across selections through call_binding."""
    names = set()
    for item in children(root):
        if item.type == "function_declaration":
            name = _identifier(item.child_by_field_name("name"), "javascript")
            _require(name not in names and name not in {"undefined", "arguments", "eval"},
                     "non-unique or special script declaration")
            names.add(name)
    pending = [root]
    while pending:
        p = pending.pop()
        _require(p.type not in {"update_expression", "augmented_assignment_expression",
                                "assignment_expression", "yield_expression", "await_expression"},
                 "open or mutable script bindings")
        if p.type == "identifier":
            _require(_identifier(p, "javascript") not in _RESTRICTED, "restricted script identifier")
        elif p.type in {"arguments", "formal_parameters"}:
            _separated(p)
        elif p.type == "number":
            _require(_number(p), "uncertain numeric spelling")
        pending.extend(children(p))
    return True


def _typed(hint, rest):
    if hint is None or hint.type != "type_annotation" or len(children(hint)) != 1:
        return False
    kind = children(hint)[0]
    if rest:
        if kind.type != "array_type" or len(children(kind)) != 1:
            return False
        kind = children(kind)[0]
    return kind.type == "predefined_type" and kind.text in _TYPES


def _formals(target, lang):
    params = target.child_by_field_name("parameters")
    _require(params and params.child_count <= 100, _LIMIT)
    items = children(params)
    _require(len(items) <= 32, _LIMIT)
    js, ark = lang == "javascript", lang == "arkts"
    names, slots = set(), []
    optional = False
    minimum = 0
    for i, item in enumerate(items):
        if js:
            pair = item.type == "assignment_pattern"
            pattern = item.child_by_field_name("left") if pair else item
            default = item.child_by_field_name("right") if pair else None
        else:
            _require(item.type in {"required_parameter", "optional_parameter"}, _PARAM)
            pattern = item.child_by_field_name("pattern")
            default = item.child_by_field_name("value")
        _require(pattern and (not default or default.type in _LIGHT), _PARAM)
        rest = pattern.type == "rest_pattern"
        site = _one(pattern) if rest else pattern
        key = _identifier(site, lang)
        _require(key not in names and key not in {"eval", "arguments", "undefined"}, _PARAM)
        names.add(key)
        if not js:
            hint = item.child_by_field_name("type")
            _require(_typed(hint, rest) or not ark and not hint and default and default.type != "null", _PARAM)
        if rest:
            _require(i + 1 == len(items) and parts(params)[-2] == item and not default
                     and item.type != "optional_parameter", "expected a final rest array")
            kind = "rest"
        elif item.type == "optional_parameter":
            _require(not default, _PARAM)
            optional, kind = True, "optional"
        elif default:
            kind = "default"
            optional |= ark
        else:
            _require(not optional, _PARAM)
            kind = "positional"
            if not js:
                minimum = i + 1
        slots.append(_Formal(site, kind, default))
    rest = bool(slots and slots[-1].kind == "rest")
    if not rest:
        # Use the existing arity rules for fixed positions, including a
        # default before a later required TypeScript parameter.
        total, lower = _web_formals(params, lang)
        _require(total == len(slots) and lower == minimum, "inconsistent positional signature")
    return tuple(slots), minimum, None if js or rest else len(slots)


class _Inputs:
    """Only immutable locals before a direct call. Store each fixed vector once."""

    def __init__(self, unit, root, call):
        self.lang = unit.lang
        self.budget = 384
        self.env, self.locals = {}, set()
        self.spread = self.holes = False
        if unit.node == root:
            _require(call.parent and call.parent.type == "expression_statement"
                     and call.parent.parent == root and children(call.parent) == [call], _DYNAMIC)
            return
        fn = unit.node
        _require(fn.parent == root and fn.type == "function_declaration"
                 and not unit.bindings.issues and not any(x.type in {"*", "async"} for x in fn.children),
                 "expected simple caller bindings")
        self.locals = {key for _, key, _, _ in unit.bindings.locals_in_order()}
        for ident in parameters(fn, self.lang):
            name = _identifier(ident, self.lang)
            _require(name not in {"undefined", "arguments", "eval"}, "uncertain caller parameter")
            self.env[name] = _Value(None)
        body = fn.child_by_field_name("body")
        _require(body and body.named_child_count <= 64, "caller statement budget exceeded")
        for stmt in children(body):
            if stmt == call.parent:
                _require(stmt.type in {"expression_statement", "return_statement"} and children(stmt) == [call],
                         "expected the selected direct call statement")
                return
            kind = stmt.child_by_field_name("kind")
            _require(stmt.type == "lexical_declaration" and kind and kind.type == "const",
                     "expected only immutable setup before the call")
            for item in children(stmt):
                key = item.child_by_field_name("name")
                init = item.child_by_field_name("value")
                name = _identifier(key, self.lang)
                _require(item.type == "variable_declarator" and init and unit.bindings.declaration(key) == key
                         and name not in self.env and name not in {"eval", "arguments"}, _DYNAMIC)
                self.env[name] = self.value(init)
        raise Unresolved("call outside the direct statement prefix")

    def value(self, item, depth=0):
        self.budget -= 1
        _require(self.budget >= 0 and depth <= 16 and item.child_count <= 160, _LIMIT)
        if item.type in _LIGHT:
            return _Value(False)
        if item.type in {"identifier", "undefined"}:
            key = item.text.decode()
            # Some grammars tag this read as 'undefined' even for a local
            # declaration. Never assign it global meaning in a lexical TDZ.
            if key in self.env:
                return self.env[key]
            _require(key == "undefined" and key not in self.locals, "unconfirmed input binding")
            return _Value(True)
        if item.type == "parenthesized_expression":
            return self.value(_one(item), depth + 1)
        if item.type == "as_expression" and self.lang in {"typescript", "tsx"}:
            syntax = parts(item)
            _require(len(syntax) == 3 and [c.type for c in syntax[1:]] == ["as", "const"]
                     and syntax[0].type == "array", _DYNAMIC)
            return self.value(syntax[0], depth + 1)
        if item.type == "unary_expression":
            syntax = parts(item)
            _require(len(syntax) == 2 and syntax[1].type == "number", _DYNAMIC)
            if syntax[0].type == "void":
                _require(self.lang != "arkts", "unconfirmed ArkTS void expression")
                return _Value(True)
            _require(syntax[0].type in {"-", "+"} and not syntax[1].text.endswith(b"n"), _DYNAMIC)
            return _Value(False)
        if item.type == "array":
            return _Value(False, self.array(item, depth))
        raise Unresolved(_DYNAMIC)

    def expand(self, spread, depth):
        self.spread = True
        cells = self.value(_one(spread), depth + 1).cells
        _require(cells is not None, _DYNAMIC)
        # A packed sparse array is one ordinary argument. Only iteration
        # actually consults indexed properties for its missing elements.
        self.holes |= any(c.hole for c in cells)
        return cells

    def array(self, array, depth):
        # Named children erase elisions. In an element position a comma
        # represents a hole, while the comma after an element is a separator.
        result, empty = [], True
        for item in parts(array)[1:-1]:
            if item.type == ",":
                if empty:
                    _require(self.lang != "arkts", "unconfirmed ArkTS array elision")
                    result.append(_Cell(item, True, True))
                empty = True
            else:
                _require(empty and item.is_named, _DYNAMIC)
                if item.type == "spread_element":
                    result.extend(self.expand(item, depth))
                else:
                    result.append(_Cell(item, self.value(item, depth + 1).undefined))
                empty = False
            _require(len(result) <= 64, _LIMIT)
        return tuple(result)

    def actuals(self, file, args, formals):
        _require(args and args.type == "arguments" and args.child_count <= 100 and len(children(args)) <= 32,
                 "written argument limit exceeded")
        groups, actuals = [], []
        for i, written in enumerate(children(args)):
            spread = written.type == "spread_element"
            start = len(actuals)
            if spread:
                if self.lang == "arkts":
                    _require(formals and formals[-1].kind == "rest" and start >= len(formals) - 1,
                             "expected expansion into an ArkTS rest parameter")
                cells = self.expand(written, 0)
            else:
                cells = [_Cell(written, self.value(written).undefined)]
            _require(start + len(cells) <= 64, _LIMIT)
            for value in cells:
                kind = "hole" if value.hole else "expanded" if spread else "direct"
                actuals.append(dict(_at(file, value.site), index=len(actuals), writtenIndex=i,
                                    kind=kind, undefined=value.undefined, parameter=None))
            groups.append(dict(_at(file, written), spread=spread, index=i,
                               arguments=list(range(start, len(actuals)))))
        return groups, actuals


def _slots(file, formals, actuals, ark):
    slots, extras = [], []
    for i, item in enumerate(formals):
        slots.append(dict(_at(file, item.site), index=i, kind=item.kind, arguments=[],
                          default=_at(file, item.default) if item.default else None))
    for index, arg in enumerate(actuals):
        if index < len(slots):
            owner = index
        elif slots and slots[-1]["kind"] == "rest":
            owner = len(slots) - 1
        else:
            extras.append(index)
            continue
        arg["parameter"] = owner
        slots[owner]["arguments"].append(index)
    for slot in slots:
        refs, kind = slot["arguments"], slot["kind"]
        if kind == "rest":
            binding = "collected" if refs else "empty"
        elif not refs:
            binding = "default" if kind == "default" else "omitted" if kind == "optional" else "missing"
        else:
            marker = actuals[refs[0]]["undefined"]
            if kind == "default":
                _require(not ark or marker is False, "unconfirmed ArkTS default selection")
                binding = "uncertain" if marker is None else "default" if marker else "bound"
            else:
                binding = "placeholder" if marker else "bound"
        slot["binding"] = binding
    return slots, extras


def _describe(flow, file, node, unit):
    resolver, ev, lang = flow.resolver, flow.ev, unit.lang
    root = ev.root_of(file)
    _require(ev.files() == (file,) and root and not root.has_error and root.descendant_count <= 4096
             and root.end_byte <= 131072 and node.descendant_count <= 512, "expected a small closed script")
    _require(node.type == "call_expression" and not node.child_by_field_name("type_arguments")
             and not any(t.type in {"optional_chain", "?."} for t in node.children),
             "expected an ordinary script call")
    _module_check(resolver, root, _module)
    # arity recognizes the two syntax families. The resolver indexes the
    # actual file language. TSX and ArkTS share this declaration grammar.
    family = "javascript" if lang == "javascript" else "typescript"
    target = _target(resolver, file, node, root, unit, family)
    name = target.child_by_field_name("name")
    formals, minimum, maximum = _formals(target, lang)
    source = _Inputs(unit, root, node)
    groups, actuals = source.actuals(file, node.child_by_field_name("arguments"), formals)
    slots, extras = _slots(file, formals, actuals, lang == "arkts")
    assumptions = ["ordinary direct call to the fixed declaration", "normal completion of argument expressions",
                   "positional shape only, with no type or compilation judgment"]
    if source.spread:
        assumptions.append("standard array iteration with no custom iterator")
    if source.holes:
        assumptions.append("no inherited indexed properties on arrays")
    issues = []
    if len(actuals) < minimum:
        issues.append("missingRequired")
    if maximum is not None and len(actuals) > maximum:
        issues.append("tooManyPositional")
    result = dict(kind="argument-slots", complete=True, reasons=[], assumptions=assumptions,
                  target=_at(file, name), call=_at(file, node), minArgs=minimum, maxArgs=maximum,
                  shape="incompatible" if issues else "compatible", written=len(groups), count=len(actuals),
                  issues=issues, parameters=slots, arguments=actuals, groups=groups, extras=extras, comparison=None)
    return result, name, formals


def _compare(file, node, contract, fact, target, formals):
    c = contract
    _require(type(c) is SlotContract and type(c.file) is str and c.file == file
             and isinstance(c.node, Node) and c.node == node and isinstance(c.target, Node) and c.target == target,
             "slot contract does not match this declaration and call")
    lo, hi = c.minimum, c.maximum
    _require(type(lo) is int and 0 <= lo <= _SAFE and (hi is None or type(hi) is int and lo <= hi <= _SAFE),
             "invalid argument count bounds")
    names = {p.site: i for i, p in enumerate(formals) if p.kind != "rest"}
    _require(type(c.required) is tuple and len(c.required) <= len(names)
             and all(isinstance(p, Node) and p in names for p in c.required)
             and len(set(c.required)) == len(c.required), "expected distinct non-rest parameter names")
    required = sorted(names[p] for p in c.required)
    missing, placeholders, unknown = [], [], []
    for i in required:
        refs = fact["parameters"][i]["arguments"]
        if not refs:
            missing.append(i)
        else:
            marker = fact["arguments"][refs[0]]["undefined"]
            if marker is True:
                placeholders.append(i)
            elif marker is None:
                unknown.append(i)
    count = "below" if fact["count"] < lo else "above" if hi is not None and fact["count"] > hi else "in-range"
    status = "violated" if count != "in-range" or missing or placeholders else "unknown" if unknown else "satisfied"
    return dict(status=status, minimum=lo, maximum=hi, count=count, required=required,
                missing=missing, placeholders=placeholders, unknown=unknown)


def describe(flow, file, node, unit, *, contract: SlotContract | None = None):
    """Return one detached shape. Apply caller requirements outside the snapshot cache."""
    try:
        ev = flow.ev
        _require(type(file) is str and len(file) <= 1024 and unit and unit.lang in _WEB
                 and ev.language_of(file) == unit.lang and isinstance(node, Node)
                 and ev.exact_node(file, *node.byte_range) == node and enclosing(node) == unit.node,
                 "expected an exact script call in this snapshot")
        if not hasattr(flow, "_argument_slots"):
            flow._argument_slots = OrderedDict()
        cache = flow._argument_slots
        key = file, node
        if key not in cache:
            try:
                entry = _describe(flow, file, node, unit)
            except Unresolved as exc:
                entry = str(exc)
            if len(cache) >= 32:
                cache.popitem(last=False)
            cache[key] = entry
        cache.move_to_end(key)
        entry = cache[key]
        if isinstance(entry, str):
            raise Unresolved(entry)
        stored, target, formals = entry
        fact = deepcopy(stored)
        if contract is not None:
            fact["comparison"] = _compare(file, node, contract, fact, target, formals)
        return fact
    except Unresolved as exc:
        reason = str(exc)
    except (ValueError, RecursionError):
        reason = "unsupported argument or scope"
    return dict(kind="argument-slots", complete=False, reasons=[reason], assumptions=[], call=None, target=None,
                minArgs=None, maxArgs=None, written=None, count=None, shape="unknown", issues=[],
                parameters=[], arguments=[], groups=[], extras=[], comparison=None)
