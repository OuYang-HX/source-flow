"""Explicit storage and reference effects in straight-line C, C++ and Rust.

This describes written syntax only. It does not infer ownership, borrow
lifetimes, implicit constructors, pointer arithmetic or addresses of subobjects.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations

from tree_sitter import Node

from .alias_state import Limit
from .direct_calls import Unresolved
from .native_effects import Expansion, check as _check, scalar_type, signature
from .object_syntax import unwrap
from .structure import position


_LITERALS = {"number_literal", "integer_literal", "float_literal", "boolean_literal", "true", "false"}
_BORROWS = {"borrow", "borrow_mut"}
_INDIRECT = _BORROWS | {"pointer"}


def _parts(node: Node) -> list[Node]:
    return [c for c in node.named_children if not c.is_extra]


def _one(node: Node) -> Node:
    parts = _parts(node)
    _check(len(parts) == 1)
    return unwrap(parts[0])


def _operator(node: Node) -> str:
    op = node.child_by_field_name("operator")
    if op:
        return op.type
    return node.child(0).type if node.child_count else ""


def _name(node: Node) -> str:
    _check(node and node.type == "identifier" and node.end_byte - node.start_byte <= 128,
           "expected simple native local")
    _check(node.text.isascii() and b"\\" not in node.text, "unsupported native identifier")
    return node.text.decode()


def _literal(node: Node | None) -> bool:
    if node is None:
        return False
    if node.type == "initializer_list":
        return all(c.type in _LITERALS for c in _parts(node))
    if node.type == "struct_expression":
        body = node.child_by_field_name("body")
        return body and all(c.type == "field_initializer" and (v := c.child_by_field_name("value"))
                            and v.type in _LITERALS for c in _parts(body))
    return node.type in _LITERALS


@dataclass(frozen=True, slots=True)
class _Variable:
    id: int
    name: str
    decl: Node
    kind: str
    mutable: bool
    readonly: bool
    typ: bytes | None


class _Locals:
    def __init__(self, unit, expansion):
        self.lang, self.file = unit.lang, expansion.file
        self.variables: dict[str, _Variable] = {}
        self.objects: list[Node] = []
        self.targets: list[int | None] = []
        self.events = []
        self.points = {}
        self.reads, self.writes = set(), set()
        self.dependencies, self.sites = {}, []
        self.height = self.arguments = 0
        root = unit.node
        _check(self.lang in {"c", "cpp", "rust"} and root.type in {"function_definition", "function_item"},
               "expected native function")
        _check(root.descendant_count <= 4096 and root.end_byte - root.start_byte <= 128 * 1024,
               "native alias syntax limit exceeded")
        cfg = unit.cfg.describe(root)
        _check(cfg["complete"] and cfg["complexity"] == 1, "unsupported native control flow")
        nodes = unit.cfg.block_nodes()
        _check(len(nodes) <= 130, "native alias statement limit exceeded")
        expansion.budget.charge(steps=len(nodes))
        self.formals = signature(root, self.lang)
        self.shared = {i for i, p in enumerate(self.formals) if p.kind != "local"}
        for p in self.formals:
            self._add(p.decl, p.kind, mutable=p.mutable, readonly=p.readonly, typ=p.typ, parameter=True)
        body = root.child_by_field_name("body")
        # Calls may occur outside the expressions we model, e.g. in alignas(...).
        # Check once per bounded body before caching any program points.
        pending = [body]
        while pending:
            part = pending.pop()
            _check(part.type not in {"new_expression", "macro_invocation"}, "unsupported native call")
            if part.type == "call_expression":
                _check(part.parent.type == "expression_statement" or
                       (self.lang == "rust" and part.parent == body), "expected standalone native call")
            if part.named_child_count:
                pending.extend(part.named_children)
        result = root.child_by_field_name("return_type" if self.lang == "rust" else "type")
        decl = root.child_by_field_name("declarator")
        self.scalar_return = (result is not None and result.type == "primitive_type"
                              and (self.lang == "rust" or (decl and decl.type == "function_declarator")))
        self.void = (result is None or result.type == "unit_type" if self.lang == "rust" else
                     self.scalar_return and result.text == b"void")
        order = sorted(range(2, len(nodes)), key=lambda i: nodes[i].start_byte)
        # Require precisely one path in source order, with no dead or nested statements.
        path = [0, *order, 1]
        edges = {(e["from"], e["to"]) for e in cfg["edges"]}
        _check(edges == set(zip(path, path[1:])), "unsupported native control flow")
        for index in order:
            node = nodes[index]
            parent = node.parent
            if parent and parent.type == "expression_statement":  # Rust return expression
                parent = parent.parent
            _check(parent == body, "unsupported native scope")
            self._step(node, index == order[-1], expansion)
            self.points[index] = self._point()
        self.points[1] = self._point()

    def _point(self):
        return (tuple(self.targets), len(self.events), len(self.dependencies), len(self.sites),
                tuple(sorted(self.reads)), tuple(sorted(self.writes)))

    def _lookup(self, node: Node) -> _Variable:
        var = self.variables.get(_name(node))
        _check(var is not None, "unresolved native local")
        return var

    def _object(self, var: _Variable) -> int:
        obj = self.targets[var.id]
        _check(obj is not None, "uninitialized native pointer")
        return obj

    def _place(self, node: Node) -> _Variable:
        """A local lvalue, a C++ reference, or exactly one explicit dereference."""
        if node.type in {"pointer_expression", "unary_expression"} and _operator(node) == "*":
            var = self._lookup(_one(node))
            _check(var.kind in _INDIRECT)
        else:
            var = self._lookup(node)
            _check(var.kind in {"local", "reference"})
        return var

    def _pointer(self, value: Node) -> _Variable:
        if value.type == "pointer_expression" and _operator(value) == "&":
            return self._place(_one(value))
        source = self._lookup(value)
        _check(source.kind == "pointer", "unsupported native pointer copy")
        return source

    def _borrow(self, expr: Node) -> tuple[str, _Variable]:
        _check(expr.type == "reference_expression" and not any(c.type == "raw" for c in expr.children),
               "expected explicit Rust borrow")
        value = expr.child_by_field_name("value")
        _check(value is not None)
        source = self._place(unwrap(value))
        mutable = any(c.type == "mutable_specifier" for c in expr.named_children)
        if mutable:
            _check(source.kind == "borrow_mut" or (source.kind == "local" and source.mutable),
                   "unsupported mutable borrow")
        return ("borrow_mut" if mutable else "borrow"), source

    def _add(self, decl: Node, kind: str, source=None, *, mutable=True, readonly=False, typ=None,
             parameter=False):
        name = _name(decl)
        _check(name not in self.variables, "unsupported native shadowing")
        _check(len(self.variables) < 64, "native alias variable limit exceeded")
        obj = None
        if kind == "local" or parameter:
            obj = len(self.objects)
            self.objects.append(decl)
        elif source is not None:
            _check(not source.readonly or readonly, "unsupported native qualifier conversion")
            _check(typ == source.typ, "unsupported native type conversion")
            obj = self._object(source)
        self.variables[name] = _Variable(len(self.targets), name, decl, kind, mutable, readonly, typ)
        self.targets.append(obj)

    def _read(self, value):
        """A scalar load copies a value, never the identity of its storage."""
        var = self._place(value)
        _check(var.typ is not None, "unsupported native scalar read")
        obj = self._object(var)
        if obj in self.shared:
            self.reads.add(obj)
        return var.typ

    def _rust(self, node: Node):
        decl = node.child_by_field_name("pattern")
        mutable = any(c.type == "mutable_specifier" for c in node.named_children)
        typ = node.child_by_field_name("type")
        expr = node.child_by_field_name("value")
        _check(expr is not None and not node.child_by_field_name("alternative"))
        value = unwrap(expr)
        if value.type == "reference_expression":
            _check(not typ or typ.type == "reference_type", "unsupported Rust reference conversion")
            kind, source = self._borrow(value)
            if typ:
                _check(not any(c.type == "lifetime" for c in typ.named_children),
                       "unsupported explicit Rust lifetime")
                writable = any(c.type == "mutable_specifier" for c in typ.named_children)
                _check(writable == (kind == "borrow_mut"), "unsupported Rust reference conversion")
                _check(source.typ == scalar_type(typ.child_by_field_name("type")))
            self._add(decl, kind, source, mutable=mutable, readonly=kind == "borrow", typ=source.typ)
        else:
            _check(not typ or typ.type in {"primitive_type", "type_identifier"})
            token = scalar_type(typ)
            if not _literal(value):
                source = self._read(value)
                _check(not typ or source == token)
                token = source
            elif not typ and value.type == "integer_literal" and value.end_byte - value.start_byte <= 24:
                raw = value.text
                if raw.isdigit():
                    token = b"i32"
                elif raw.endswith((b"i32", b"u32")) and raw[:-3].isdigit():
                    token = raw[-3:]
            self._add(decl, "local", mutable=mutable, readonly=not mutable, typ=token)

    def _declaration(self, node: Node):
        typ = node.child_by_field_name("type")
        decls = node.children_by_field_name("declarator")
        _check(typ and typ.type in {"primitive_type", "sized_type_specifier", "type_identifier",
                                    "struct_specifier", "placeholder_type_specifier"} and decls)
        _check(not typ.child_by_field_name("body") and not any(
            c.type == "storage_class_specifier" for c in node.named_children), "unsupported native storage")
        auto = self.lang == "cpp" and typ.text == b"auto"
        token = scalar_type(typ)
        readonly = any(c.type == "type_qualifier" and c.text == b"const" for c in node.named_children)
        for item in decls:
            decl, value = item, None
            if item.type == "init_declarator":
                decl, expr = item.child_by_field_name("declarator"), item.child_by_field_name("value")
                _check(decl and expr)
                value = unwrap(expr)
            if decl.type == "reference_declarator":
                _check(self.lang == "cpp" and _operator(decl) == "&" and value)
                source = self._place(value)
                self._add(_one(decl), "reference", source, readonly=readonly or (auto and source.readonly),
                          typ=source.typ if auto else token)
            elif decl.type == "pointer_declarator":
                _check(decl.named_child_count == 1, "unsupported pointer qualifiers")
                source = self._pointer(value) if value else None
                self._add(decl.child_by_field_name("declarator"), "pointer", source, readonly=readonly,
                          typ=source.typ if auto and source else token)
            elif auto and value and value.type in {"pointer_expression", "identifier"}:
                source = self._pointer(value)
                self._add(decl, "pointer", source, mutable=not readonly, readonly=source.readonly, typ=source.typ)
            else:
                if value is not None and not _literal(value):
                    _check(token and token == self._read(value), "unsupported native local initializer")
                small = (auto and value and value.type == "number_literal" and
                         value.end_byte - value.start_byte <= 4 and value.text.isdigit())
                self._add(decl, "local", readonly=readonly, typ=b"int" if small else token)

    def _event(self, site, kind, via, objects):
        _check(len(self.events) < 64, "native alias mutation limit exceeded")
        # Formal effects name the paths used. Other formals can already alias
        # those paths, even though a particular caller may pass distinct locals.
        shared = objects & self.shared
        self.writes.update(shared)
        affected = [i for i, obj in enumerate(self.targets)
                    if obj in objects or (shared and obj in self.shared)]
        self.events.append(dict(kind=kind, via=via, affected=affected, objects=sorted(objects),
                                **position(site)))

    def _write(self, target: Node, value: Node | None, plain: bool):
        if target.type == "identifier" and (var := self._lookup(target)).kind in _INDIRECT:
            # Rebinding the pointer/borrow changes its target, not the pointee.
            _check(plain and value and var.mutable, "unsupported native reference update")
            if var.kind == "pointer":
                source = self._pointer(value)
            else:
                kind, source = self._borrow(value)
                _check(kind == var.kind)
            _check(source.typ == var.typ and (not source.readonly or var.readonly))
            self.targets[var.id] = self._object(source)
            return
        if value is not None and not _literal(value):
            self._read(value)
        if target.type == "field_expression":
            base = target.child_by_field_name("argument") or target.child_by_field_name("value")
            _check(base is not None)
            base = unwrap(base)
            if self.lang == "rust":
                # Rust's field_expression uses an anonymous dot, including (*p).width.
                via = self._lookup(base) if base.type == "identifier" else self._place(base)
            elif _operator(target) == "->":
                via = self._lookup(base)
                _check(via.kind == "pointer")
            else:
                _check(_operator(target) == ".")
                via = self._place(base)
            _check(via.typ is None, "expected native aggregate")
        else:
            via = self._place(target)
        _check(not via.readonly, "unsupported immutable write")
        obj = self._object(via)
        if not plain and obj in self.shared:
            self.reads.add(obj)
        self._event(target, "field" if target.type == "field_expression" else "write", via.id, {obj})

    def _return(self, value: Node):
        _check(self.scalar_return and not self.void, "unsupported native return")
        if value.type not in _LITERALS:
            self._read(value)

    def _actual(self, formal, arg):
        if formal.kind == "pointer":
            var = self._pointer(arg)
        elif formal.kind == "reference":
            var = self._place(arg)
        elif arg.type == "reference_expression":
            kind, var = self._borrow(arg)
            _check(kind == formal.kind, "unsupported Rust reference conversion")
        else:
            var = self._lookup(arg)
            _check(var.kind == formal.kind, "expected explicit Rust reference")
        _check(var.typ == formal.typ and (not var.readonly or formal.readonly),
               "unsupported native argument conversion")
        return var

    def _call(self, node, expansion):
        target, callee = expansion.resolve(node, self.lang)
        self.height = max(self.height, 1 + callee.height)
        for dep in (target.unit, *callee.dependencies):
            self.dependencies.setdefault(dep, len(self.dependencies))
        self.arguments += len(target.arguments)
        _check(len(self.dependencies) <= 64 and len(self.sites) < 64 and self.arguments <= 256,
               "native alias call evidence limit exceeded")
        inputs, written, through = [], set(), set()
        for i, (formal, expr) in enumerate(zip(callee.formals, target.arguments, strict=True)):
            arg = unwrap(expr)
            if formal.kind == "local":
                _check(arg.type in _LITERALS or self._read(arg) == formal.typ)
                continue
            var = self._actual(formal, arg)
            obj = self._object(var)
            inputs.append(dict(parameter=i, variable=var.id, objects=[obj]))
            if i in callee.reads and obj in self.shared:
                self.reads.add(obj)
            if i in callee.writes:
                written.add(obj)
                through.add(var.id)
        if written:
            self._event(node, "call", through.pop() if len(through) == 1 else None, written)
        self.sites.append(dict(position(node), target=self.dependencies[target.unit], inputs=inputs,
                               resultObjects=[], writtenObjects=sorted(written)))

    def _step(self, node: Node, last: bool, expansion):
        if node.type == "expression_statement":
            if not _parts(node):
                return
            node = _one(node)
        if node.type == "declaration":
            self._declaration(node)
        elif node.type == "let_declaration":
            self._rust(node)
        elif node.type == "call_expression":
            self._call(node, expansion)
        elif node.type in {"assignment_expression", "compound_assignment_expr"}:
            left, right = node.child_by_field_name("left"), node.child_by_field_name("right")
            _check(left and right)
            plain = node.type == "assignment_expression" and (self.lang == "rust" or _operator(node) == "=")
            self._write(unwrap(left), unwrap(right), plain)
        elif node.type == "update_expression":
            self._write(_one(node), None, False)
        elif node.type in {"return_statement", "return_expression"}:
            if _parts(node):
                self._return(_one(node))
        elif last and self.lang == "rust" and node.type != "empty_statement":
            self._return(unwrap(node))
        elif node.type != "empty_statement":
            raise Unresolved("unsupported native alias statement")

    def report(self, node: Node, block: int) -> dict:
        _check(block in self.points, "missing native alias program point")
        targets, count, deps, sites, reads, writes = self.points[block]
        variables = []
        selected = None
        for var in self.variables.values():
            obj = targets[var.id] if var.id < len(targets) else None
            visible = var.id < len(targets)
            variables.append(dict(id=var.id, name=var.name, declaration=position(var.decl),
                                  objects=[] if obj is None else [obj], visible=visible,
                                  unknown=visible and obj is None, other=not visible))
            if node.type == "identifier" and node.text == var.decl.text and visible:
                selected = var.id
        pairs = []
        for left, right in combinations(range(len(targets)), 2):
            a, b = targets[left], targets[right]
            if (a is not None and a == b) or (a in self.shared and b in self.shared):
                _check(len(pairs) < 256, "native alias pair limit exceeded")
                pairs.append(dict(left=left, right=right, relation="must" if a == b else "may"))
        objects = [dict(id=i, kind="local", **position(decl)) for i, decl in enumerate(self.objects)]
        for i in self.shared:
            objects[i].update(kind="parameter", parameter=i, depth=0)
        return dict(selected=selected, variables=variables, pairs=pairs, mutations=self.events[:count],
                    objects=objects, calls=[dict(file=self.file, **position(n))
                                            for n, i in self.dependencies.items() if i < deps],
                    callSites=self.sites[:sites], reads=list(reads), writes=list(writes))


def describe(unit, node: Node, *, index, file) -> dict:
    """Report the state after the selected statement, or at function exit."""
    whole = node == unit.node
    block = 1 if whole else unit.cfg.describe(node)["selectedBlock"]
    reasons = []
    try:
        analysis = Expansion(index, file, _Locals).visit(unit)
        data = analysis.report(node, block)
    except (Unresolved, Limit) as exc:
        reasons = [str(exc)]
        data = dict(selected=None, variables=[], objects=[], mutations=[], pairs=[], calls=[], callSites=[])
    effects = dict(reads=data.pop("reads", []), writes=data.pop("writes", []),
                   escapes=[], returns=[], returnsMembers=[], returnsFresh=False,
                   returnsOther=not reasons, returnsUnknown=bool(reasons))
    return dict(complete=not reasons, reasons=reasons, point="exit" if whole else "after-statement",
                selectedBlock=block, effects=effects, **data)
