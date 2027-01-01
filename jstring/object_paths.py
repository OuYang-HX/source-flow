"""Bounded Java reference identities with per-valuation fields and call contexts.

Only fresh instances of resolved, ordinary classes enter the heap. Addresses
include constructor and call sites, so equal field-initializer syntax at two
different allocations does not identify the resulting objects.
"""
from __future__ import annotations

from collections import OrderedDict
from copy import deepcopy
from dataclasses import dataclass
from itertools import combinations

from tree_sitter import Node

from .argument_origins import _name
from .arguments import _at
from .direct_calls import Unresolved, _require, arguments, parameters
from .domain import Address
from .field_types import JavaFields
from .model import children, text
from .structure import enclosing, position
from .symbols import Owner, _modifiers
from .type_facts import _Inference
from .typed_calls import TypedCalls


_UNKNOWN, _NULL, _TEXT, _NUMBER, _VOID = (object() for _ in range(5))
_PRIMITIVES = {"boolean_type", "integral_type", "floating_point_type"}
_BLOCKS = {"entry", "exit", "branch", "statement", "return"}


@dataclass(frozen=True, slots=True)
class _Occurrence:
    """Optional identity for repeated visits to one allocation in a call path."""
    file: str
    site: Node
    context: tuple[Node, ...]
    visit: int


_REFS = (Address, _Occurrence)


class _Capacity(Unresolved):
    """A budget failure, also compatible with the original unknown result."""


def _limit(ok, message):
    if not ok:
        raise _Capacity(message)


def _field(node, role):
    value = node.child_by_field_name(role)
    _require(value, "missing Java syntax")
    return value


def _base(node):
    answer = dict(kind="object-paths", point="after-statement", complete=False, variables=[],
                  pairs=[], allocations=[], inputFlags=[], paths=[], calls=[], fields=[], assumptions=[])
    if isinstance(node, Node):
        answer.update(position(node))
    return answer


def _visible(source, owner, member):
    if source.node == owner.node:
        return
    mods = _modifiers(member)
    same = source.qualified_name.rpartition(".")[0] == owner.qualified_name.rpartition(".")[0]
    _require("private" not in mods and (same or "public" in mods and "public" in _modifiers(owner.node)),
             "inaccessible Java declaration")


def _kind(decl):
    parent = decl.parent
    if parent.child_by_field_name("dimensions"):
        return "reference"
    if parent.type == "variable_declarator":
        parent = parent.parent
    hint = _field(parent, "type")
    return hint.type if hint.type in _PRIMITIVES else "reference"


def _stored(kind, value):
    # Never equate boxing, unboxing, strings or unknown input references to
    # a fresh object. Unmodelled values cannot decide control flow.
    if kind == "reference":
        return value if isinstance(value, _REFS) or value is _NULL else _UNKNOWN
    if kind == "boolean_type":
        return value if type(value) is bool else _UNKNOWN
    return _NUMBER if value is _NUMBER else _UNKNOWN


class _Class:
    """Declaration order matters for instance initializers."""

    def __init__(self, file, owner, *, hierarchy=False):
        node = owner.node
        _require(node.type == "class_declaration" and node.parent.type == "program"
                 and not node.child_by_field_name("type_parameters")
                 and (hierarchy or not any(node.child_by_field_name(k) for k in ("superclass", "interfaces")))
                 and node.descendant_count <= 8192 and len(file) <= 1024, "unsupported Java class")
        self.file, self.owner = file, owner
        self.fields, self.constructors = {}, {}
        for member in children(_field(node, "body")):
            if member.type == "field_declaration":
                _require(not _modifiers(member).intersection({"static", "volatile"}), "nonlocal field storage")
                for var in member.children_by_field_name("declarator"):
                    decl = _field(var, "name")
                    key = _name(decl)
                    _require(key not in self.fields and len(self.fields) < 32, "ambiguous or excessive fields")
                    self.fields[key] = decl, _kind(decl), var.child_by_field_name("value")
            elif member.type == "constructor_declaration":
                size = len(parameters(member, "java"))
                self.constructors.setdefault(size, []).append(member)
            else:
                _require(member.type == "method_declaration", "unsupported class member or initializer")

    def constructor(self, size):
        if not self.constructors and size == 0:
            return None
        matches = self.constructors.get(size, ())
        _require(len(matches) == 1, "missing or ambiguous constructor")
        return matches[0]


class _Cache:
    """Passive syntax and detached reports owned by the current DataFlow."""

    def __init__(self):
        self.classes, self.reports = OrderedDict(), OrderedDict()
        self.weight = 0

    def metadata(self, resolver, owner):
        node = owner.node
        if node not in self.classes:
            self.classes[node] = _Class(resolver._locations[node.parent], owner)
            if len(self.classes) > 64:
                self.classes.popitem(last=False)
        self.classes.move_to_end(node)
        return self.classes[node]

    def save(self, key, report):
        size = 1 + sum(len(report[k]) for k in ("variables", "pairs", "inputFlags", "fields", "calls"))
        size += sum(2 + len(a["context"]) for a in report["allocations"])
        size += len(report["paths"]) * (1 + len(report["variables"]))
        self.weight += size
        self.reports[key] = report, size
        while self.weight > 8192 or len(self.reports) > 128:
            self.weight -= self.reports.popitem(last=False)[1][1]


@dataclass(slots=True)
class _Frame:
    file: str
    owner: Owner
    unit: object
    receiver: Address | _Occurrence | None
    context: tuple[Node, ...]
    values: dict

    def binding(self, node):
        return self.unit.bindings.declaration(node) if self.unit else None


class _Query:
    def __init__(self, flow, cache):
        self.flow, self.cache = flow, cache
        self.index = flow.resolver.types._java_index()
        self.inference = _Inference(flow.resolver.types)
        self.storage = JavaFields(flow.resolver)
        self.declarations, self.types = {}, {}
        self.remaining = 16384
        self.methods, self.classes = {}, {}
        self.allocations, self.calls, self.fields, self.sites = {}, {}, {}, {}
        self.active = set()

    def charge(self, amount=1):
        self.remaining -= amount
        _limit(self.remaining >= 0, "object path work limit exceeded")

    def metadata(self, owner):
        _require(isinstance(owner, Owner), "unresolved or ambiguous declaring type")
        if owner.node not in self.classes:
            _limit(len(self.classes) < 32, "object type limit exceeded")
            self.charge(1 + _field(owner.node, "body").named_child_count)
            self.classes[owner.node] = self.cache.metadata(self.flow.resolver, owner)
        return self.classes[owner.node]

    def external_write(self, info, node, target):
        return "static" not in _modifiers(node) and _name(target) in info.fields

    def method(self, file, node):
        if node not in self.methods:
            self.charge(node.descendant_count)
            _require(node.type in {"method_declaration", "constructor_declaration"}
                     and node.descendant_count <= 1536
                     and not _modifiers(node).intersection({"native", "synchronized", "abstract"}),
                     "unsupported Java method")
            info = self.metadata(self.index.owner(file, node))
            unit = self.flow.unit_for(node, "java")
            ir = unit.ir
            params = parameters(node, "java")
            _require(ir.bindings is unit.bindings and not unit.bindings.issues and len(ir.slots) <= 64
                     and tuple(ir.params) == params and len(params) <= 16
                     and all(b["kind"] in _BLOCKS for b in ir.blocks), "unsupported control flow or bindings")
            if ir.reasons:
                # A plain "field = value" can be an implicit this-store.
                # Only discharge the local IR warning when *all* such sites
                # correspond to declared instance fields, with no other loss.
                writes = {ins.action.target for block in ir.code for ins in block if ins.slot is None
                          and ins.action.kind == "bind" and not ins.action.compound and ins.action.value}
                _require(ir.reasons == ["non-local or unbound write"]
                         and writes and writes == set(unit.bindings.external_writes())
                         and all(w.parent.type == "assignment_expression" and self.external_write(info, node, w)
                                 for w in writes), "unsupported control flow or bindings")
            # The shared statement adapter can erase reference casts. Do not
            # treat a potentially failing cast as an ordinary identity edge.
            pending = [_field(node, "body")]
            while pending:
                part = pending.pop()
                _require(part.type not in {"cast_expression", "instanceof_expression",
                                          "explicit_constructor_invocation"}, "unsupported conversion or dispatch")
                if part.type == "identifier":
                    _name(part)
                pending.extend(part.named_children)
            self.methods[node] = info, unit, params
        return self.methods[node]

    def context(self, frame, node):
        self.invocations += 1
        _limit(len(frame.context) < 5 and self.invocations <= 64, "object path call limit exceeded")
        self.sites[node] = frame.file
        return (*frame.context, node)

    def member(self, frame, base, name, site, *, store=False):
        _require(isinstance(base, _REFS) and base in self.heap, "unproved field receiver")
        info, values = self.heap[base]
        key = _name(name)
        _require(key in info.fields, "unknown instance field")
        decl, kind, _ = info.fields[key]
        member = decl.parent.parent
        _visible(frame.owner, info.owner, member)
        if "final" in _modifiers(member):
            _require(not store or frame.unit.node.type == "constructor_declaration" and base == frame.receiver,
                     "unsupported final write")
        else:
            _require(self.storage.confirms(info.owner, info.file, key, decl.parent),
                     "unconfirmed field declaration")
        self.declarations[site] = info.file, member
        self.fields[frame.file, site, info.file, decl, store] = None
        _limit(len(self.fields) <= 128, "field evidence limit exceeded")
        return values, key, kind

    def allocate(self, frame, node, depth):
        hint = _field(node, "type")
        _require(hint.type in {"type_identifier", "scoped_type_identifier"}
                 and hint.end_byte - hint.start_byte <= 256 and text(hint) == hint.text.decode()
                 and not any(c.type in {".", "class_body", "type_arguments"} for c in node.children),
                 "unsupported object creation")
        caller = self.index.owner(frame.file, node)
        _require(isinstance(caller, Owner), "unsupported object creation scope")
        info = self.metadata(self.index.declared_type(caller, text(hint)))
        args = children(_field(node, "arguments"))
        ctor = info.constructor(len(args))
        _visible(frame.owner, info.owner, ctor or info.owner.node)
        return self.materialize(frame, node, depth, info, args, ctor)

    def address(self, frame, node):
        return Address(frame.file, node, frame.context)

    def allocated_fields(self, info):
        return info.fields

    def materialize(self, frame, node, depth, info, args, ctor):
        context = self.context(frame, node)
        actual = [self.expr(frame, arg, depth + 1) for arg in args]
        ref = self.address(frame, node)
        fields = self.allocated_fields(info)
        self.slots += len(fields)
        _require(ref not in self.heap and len(self.heap) < 32 and self.slots <= 64,
                 "repeated or excessive heap storage")
        self.allocations.setdefault(ref, (len(self.allocations), info))
        _limit(len(self.allocations) <= 96, "allocation evidence limit exceeded")
        self.charge(1 + len(fields))
        values = {key: _NULL if kind == "reference" else False if kind == "boolean_type" else _NUMBER
                  for key, (_, kind, _) in fields.items()}
        self.heap[ref] = info, values
        initial = _Frame(info.file, info.owner, None, ref, context, {})
        for key, (decl, kind, value) in fields.items():
            if value is not None:
                values[key] = _stored(kind, self.expr(initial, value, depth + 1))
                self.fields[info.file, value, info.file, decl, True] = None
                _limit(len(self.fields) <= 128, "field evidence limit exceeded")
        if ctor:
            self.link(frame.file, node, info.file, ctor)
            self.run(info.file, ctor, actual, ref, context)
        return ref

    def link(self, file, node, target, method):
        self.calls[file, node, target, _field(method, "name")] = None
        _limit(len(self.calls) <= 96, "call evidence limit exceeded")

    def signature(self, frame, node, depth=0):
        """Static type of a call operand, independent of its allocated class."""
        self.charge()
        _limit(depth <= 16, "excessive call operand depth")
        if node in self.types:
            return self.types[node]
        if node.type == "this":
            result = "custom", frame.owner
        elif node in self.declarations:
            file, target = self.declarations[node]
            _require(not target.child_by_field_name("dimensions"), "unsupported array result")
            result = self.inference.declared(file, _field(target, "type")).key
        elif node.type == "parenthesized_expression":
            result = self.signature(frame, children(node)[0], depth + 1)
        elif node.type == "ternary_expression":
            result = self.signature(frame, _field(node, "consequence"), depth + 1)
            _require(result == self.signature(frame, _field(node, "alternative"), depth + 1),
                     "unproved conditional operand type")
        elif node.type == "binary_expression" and _field(node, "operator").type == "+":
            # expr() only admits concatenation of ordinary string literals.
            _require(all(self.signature(frame, _field(node, key), depth + 1) == ("java.lang.String", None)
                         for key in ("left", "right")), "unproved argument conversion")
            result = "java.lang.String", None
        else:
            result = self.inference.expr(frame.file, node).key
        self.types[node] = result
        return result

    def parameter_type(self, file, hint):
        if hint not in self.types:
            self.types[hint] = self.inference.declared(file, hint).key
        return self.types[hint]

    def invoke(self, frame, node, depth):
        context = self.context(frame, node)
        base = node.child_by_field_name("object")
        args = arguments(node, "java")
        _limit(len(args) <= 16, "argument count limit exceeded")
        # An exact allocation has an exact run-time class even if the method
        # could be overridden on some *other* receiver. Open input receivers
        # never acquire this privilege.
        if base is not None and (base.type != "identifier" or frame.binding(base)):
            receiver = self.expr(frame, base, depth + 1)
            _require(isinstance(receiver, _REFS) and receiver in self.heap, "unproved method receiver")
            info = self.heap[receiver][0]
            _require(isinstance(info, _Class), "unsupported indexed method receiver")
            _require(self.signature(frame, base) == ("custom", info.owner), "unproved static receiver type")
            group = self.index.method_group(frame.owner, None, _name(_field(node, "name")), receiver=info.owner)
            _require(not isinstance(group, str) and len(group[1]) == 1, "uncertain instance dispatch")
            method = group[1][0]
            _require("static" not in _modifiers(method), "non-instance target")
            file = info.file
        else:
            target = self.flow.resolver.resolve(frame.file, node)
            file, method = target.file, target.unit
            info = self.metadata(self.index.owner(file, method))
            receiver = None if "static" in _modifiers(method) else frame.receiver
        _visible(frame.owner, info.owner, method)
        self.link(frame.file, node, file, method)
        actual = [self.expr(frame, arg, depth + 1) for arg in args]
        # A unique declaration on the allocated class does not exclude an
        # overload inherited from java.lang.Object. Check the static types
        # even if an ordinary single-target lookup skipped signature matching.
        params = self.method(file, method)[2]
        _require(len(params) == len(args), "argument count mismatch")
        for arg, param in zip(args, params, strict=True):
            hint = _field(param.parent, "type")
            _require(not param.parent.child_by_field_name("dimensions")
                     and self.parameter_type(file, hint) == self.signature(frame, arg), "unproved exact method signature")
        self.declarations[node] = file, method
        return self.run(file, method, actual, receiver, context)

    def expr(self, frame, node, depth=0):
        self.charge()
        _limit(depth <= 24 and node.child_count <= 64, "object expression limit exceeded")
        kind = node.type
        if kind == "parenthesized_expression":
            parts = children(node)
            _require(len(parts) == 1, "unsupported grouping")
            return self.expr(frame, parts[0], depth + 1)
        if kind == "this":
            return frame.receiver or _UNKNOWN
        if kind == "identifier":
            decl = frame.binding(node)
            if decl:
                _require(decl in frame.values, "uninitialized read")
                return frame.values[decl]
            values, key, _ = self.member(frame, frame.receiver, node, node)
            return values[key]
        if kind == "field_access":
            base = self.expr(frame, _field(node, "object"), depth + 1)
            values, key, _ = self.member(frame, base, _field(node, "field"), node)
            return values[key]
        if kind == "object_creation_expression":
            return self.allocate(frame, node, depth)
        if kind == "method_invocation":
            return self.invoke(frame, node, depth)
        if kind in {"true", "false"}:
            return kind == "true"
        if kind == "null_literal":
            return _NULL
        if kind == "string_literal":
            return _TEXT
        if kind in {"decimal_integer_literal", "hex_integer_literal", "octal_integer_literal",
                    "binary_integer_literal", "decimal_floating_point_literal", "hex_floating_point_literal"}:
            return _NUMBER
        if kind == "ternary_expression":
            flag = self.expr(frame, _field(node, "condition"), depth + 1)
            _require(type(flag) is bool, "unproved conditional expression")
            return self.expr(frame, _field(node, "consequence" if flag else "alternative"), depth + 1)
        if kind == "unary_expression" and _field(node, "operator").type == "!":
            flag = self.expr(frame, _field(node, "operand"), depth + 1)
            _require(type(flag) is bool, "unproved Boolean expression")
            return not flag
        if kind == "binary_expression":
            op = _field(node, "operator").type
            a = self.expr(frame, _field(node, "left"), depth + 1)
            if (op == "&&" and a is False) or (op == "||" and a is True):
                return a
            b = self.expr(frame, _field(node, "right"), depth + 1)
            if op in {"&&", "||"} and type(a) is type(b) is bool:
                return b
            if op in {"==", "!="} and (type(a) is type(b) is bool or
                                        all(isinstance(x, _REFS) or x is _NULL for x in (a, b))):
                return (a == b) == (op == "==")
            if op == "+" and a is b is _TEXT:
                return _TEXT
        raise Unresolved("unsupported object expression")

    def indexed_store(self, frame, site, value):
        raise Unresolved("unsupported indexed store")

    def allocation(self, ref, i, info):
        return dict(_at(ref.file, ref.site), id=i, declaration=_at(info.file, _field(info.owner.node, "name")),
                    context=[_at(self.sites[site], site) for site in ref.context])

    def run(self, file, method, actuals, receiver, context, *, selected=None):
        _require(method not in self.active, "recursive object call")
        info, unit, params = self.method(file, method)
        _require(len(params) == len(actuals), "argument count mismatch")
        env = {p: _stored(_kind(p), a) for p, a in zip(params, actuals, strict=True)}
        frame = _Frame(file, info.owner, unit, receiver, context, env)
        self.active.add(method)
        ir, seen, block, result = unit.ir, set(), 0, _VOID
        while block != 1:
            self.charge()
            _require(block not in seen, "cyclic object path")
            seen.add(block)
            branch = None
            for ins in ir.code[block]:
                action = ins.action
                _require(not ins.conditional and not action.compound, "unsupported compound write")
                if action.kind == "store" or (action.kind == "bind" and ins.slot is None):
                    site = action.target
                    if site.type == "array_access":
                        self.indexed_store(frame, site, action.value)
                        continue
                    if site.type == "identifier":
                        base, name = receiver, site
                    else:
                        _require(site.type == "field_access", "unsupported indexed store")
                        base = self.expr(frame, _field(site, "object"))
                        name = _field(site, "field")
                    values, key, kind = self.member(frame, base, name, site, store=True)
                    values[key] = _stored(kind, self.expr(frame, action.value))
                    continue
                value = self.expr(frame, action.value) if action.value else _VOID
                if action.kind == "bind":
                    if value is _VOID:
                        env.pop(ins.slot, None)
                    else:
                        env[ins.slot] = _stored(_kind(ins.slot), value)
                elif action.kind == "test":
                    _require(type(value) is bool, "unproved branch input")
                    branch = value
                elif action.kind == "return":
                    result = value
                else:
                    _require(action.kind == "expr", "unsupported object instruction")
            if selected == block:
                self.active.remove(method)
                return env
            candidates = [dst for dst, label in ir.succ[block] if
                          (label in {"true", "false"} and branch is (label == "true")) or
                          (branch is None and label in {"next", "return"})]
            _require(len(candidates) == 1, "ambiguous object transition")
            block = candidates[0]
        self.active.remove(method)
        return result if selected is None else None

    def describe(self, file, node, unit):
        _require(unit.node.type == "method_declaration", "expected a Java method")
        _, unit, params = self.method(file, unit.node)
        ir = unit.ir
        blocks = ir.selected(node)
        _require(len(blocks) == 1 and ir.blocks[blocks[0]]["kind"] in {"statement", "return"},
                 "expected a single executable statement")
        block = blocks[0]
        return self.relations(file, node, unit, params, block)

    def relations(self, file, node, unit, params, block):
        ir = unit.ir
        flags = [p for p in params if _kind(p) == "boolean_type"]
        _limit(len(flags) <= 5, "Boolean path limit exceeded")
        visible = [(decl, name) for decl, name, scope, start in unit.bindings.locals_in_order()
                   if _kind(decl) == "reference" and start <= ir.nodes[block].end_byte
                   and scope.start_byte <= node.start_byte and node.end_byte <= scope.end_byte]
        _limit(len(visible) * (len(visible) - 1) // 2 <= 256, "object pair limit exceeded")
        paths = self.object_rows(file, unit, params, block, flags, visible)
        _require(paths, "no reaching Boolean input")
        variables, pairs = [], []
        for i, (decl, name) in enumerate(visible):
            ids = {p["objects"][i] for p in paths}
            variables.append(dict(id=ir.slots[decl], name=name, declaration=position(decl), visible=True,
                                  objects=sorted(ids - {None}), unknown=None in ids))
        self.charge(len(paths) * (len(visible) * (len(visible) - 1) // 2))
        for i, j in combinations(range(len(visible)), 2):
            left, right = variables[i], variables[j]
            if left["unknown"] or right["unknown"]:
                relation = "unknown"
            else:
                same = {p["objects"][i] == p["objects"][j] for p in paths}
                relation = "may" if len(same) == 2 else "must" if True in same else "distinct"
            pairs.append(dict(left=left["id"], right=right["id"], relation=relation))
        allocations = [self.allocation(ref, i, info) for ref, (i, info) in self.allocations.items()]
        result = _base(node)
        result.update(complete=True, reasons=[], selectedBlock=block, variables=variables,
                      pairs=pairs, paths=paths, allocations=allocations,
                      inputFlags=[_at(file, f) for f in flags],
                      calls=[dict(site=_at(f, n), target=_at(t, d)) for f, n, t, d in self.calls],
                      fields=[dict(site=_at(f, n), declaration=_at(t, d), kind="write" if w else "read")
                              for f, n, t, d, w in self.fields],
                      assumptions=["valid Java in the supplied snapshot", "ordinary single-threaded evaluation",
                                   "normal completion through the selected statement"])
        return result

    def object_rows(self, file, unit, params, block, flags, visible):
        paths = []
        for mask in range(1 << len(flags)):
            self.heap, self.slots, self.invocations = {}, 0, 0
            assignment = {p: bool(mask & (1 << i)) for i, p in enumerate(flags)}
            actuals = [assignment.get(p, _UNKNOWN) for p in params]
            env = self.run(file, unit.node, actuals, None, (), selected=block)
            if env is not None:
                ids = [self.allocations[env[d]][0] if isinstance(env.get(d), _REFS) else None
                       for d, _ in visible]
                paths.append(dict(mask=mask, objects=ids))
        return paths


def describe(flow, file: str, node: Node, unit) -> dict:
    """Project the finite object relation after the selected Java statement."""
    return deepcopy(_snapshot(flow, file, node, unit))


def _snapshot(flow, file, node, unit):
    """Borrow this snapshot's report. Detach before returning to a caller."""
    try:
        _require(type(file) is str and len(file) <= 1024 and isinstance(node, Node) and unit
                 and unit.lang == "java" and flow.ev.language_of(file) == "java"
                 and isinstance(flow.resolver, TypedCalls) and flow.resolver.ev is flow.ev
                 and flow.ev.exact_node(file, *node.byte_range) == node and unit.node == enclosing(node),
                 "expected a current Java statement")
        cache = getattr(flow, "_object_path_cache", None)
        if cache is None:
            cache = flow._object_path_cache = _Cache()
        key = file, node
        if key in cache.reports:
            cache.reports.move_to_end(key)
            return cache.reports[key][0]
        try:
            result = _Query(flow, cache).describe(file, node, unit)
        except Unresolved as exc:
            result = dict(_base(node), reasons=[str(exc)])
        cache.save(key, result)
        return result
    except Unresolved as exc:
        reason = str(exc)
    except (ValueError, RecursionError, OverflowError):
        reason = "unsupported or excessive Java object scope"
    return dict(_base(node), reasons=[reason])
