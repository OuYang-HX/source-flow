"""One-dimensional reference arrays in the per-visit Java observation store."""
from dataclasses import dataclass

from .arguments import _at
from .direct_calls import _require
from .model import children, text
from .object_paths import _NULL, _REFS, _field, _limit
from .predicates import parts
from .symbols import Owner


@dataclass(frozen=True, slots=True)
class Array:
    # None represents an array whose runtime component is java.lang.Object.
    component: Owner | None


class ReferenceArrays:
    def is_object(self, frame, hint):
        if hint.text not in (b"Object", b"java.lang.Object"):
            return False
        if hint.text == b"Object" and isinstance(self.index.declared_type(frame.owner, "Object"), Owner):
            return False
        top = self.index.top(frame.owner)
        name = self.index.base.external_type(top, hint.text.decode(), "java.lang.Object")
        return bool(name and name[0] == "java.lang.Object")

    def leaf(self, frame, node, info):
        self.visits[node, frame.context] += 1
        ref = self.address(frame, node)
        self.leaves += 1
        _limit(self.leaves + len(self.heap) <= 32, "observation heap limit exceeded")
        self.allocations.setdefault(ref, (len(self.allocations), info))
        _limit(len(self.allocations) <= 96, "allocation evidence limit exceeded")
        return ref

    def allocation(self, ref, i, info):
        if info is not None and not isinstance(info, Array):
            return super().allocation(ref, i, info)
        record = dict(_at(ref.file, ref.site), id=i, visit=ref.visit,
                      context=[_at(self.sites[site], site) for site in ref.context])
        if info is None:
            return dict(record, builtin="java.lang.Object")
        if info.component is None:
            return dict(record, array=True, builtin="java.lang.Object")
        file = self.flow.resolver._locations[self.index.top(info.component).node.parent]
        return dict(record, array=True, element=_at(file, info.component.node))

    def new_array(self, frame, node, depth):
        if node.type == "array_initializer":
            _require(node.parent.type == "variable_declarator", "expected a declared reference array")
            decl = _field(node.parent.parent, "type")
            _require(decl.type == "array_type" and not node.parent.child_by_field_name("dimensions"),
                     "expected one declared dimension")
            hint, dims, init = _field(decl, "element"), _field(decl, "dimensions"), node
        else:
            hint, dims = _field(node, "type"), _field(node, "dimensions")
            init = node.child_by_field_name("value")
            _require(children(node) == [hint, dims] + ([init] if init else []),
                     "expected one array dimension")
        _require(hint.type in ("type_identifier", "scoped_type_identifier"), "expected reference elements")
        component = None
        if not self.is_object(frame, hint):
            _require(hint.type == "type_identifier" and hint.end_byte - hint.start_byte <= 256
                     and text(hint) == hint.text.decode(), "unsupported reference element")
            component = self.index.declared_type(frame.owner, text(hint))
            _require(isinstance(component, Owner), "unresolved array element")
            if component.node.type == "interface_declaration":
                self.hierarchy.check_interface(component)
            else:
                self.hierarchy.lineage(component)
        if init:
            _require(dims.type == "dimensions" and [n.type for n in parts(dims)] == ["[", "]"],
                     "expected one initializer dimension")
            elements = children(init)
            size = len(elements)
        else:
            terms = children(dims)
            _require(dims.type == "dimensions_expr" and len(terms) == 1, "expected a length expression")
            size = self.expr(frame, terms[0], depth + 1)
        _require(type(size) is int and size >= 0, "unproved array length")
        self.slots += size
        _limit(self.slots <= 64, "array storage limit exceeded")
        self.charge(size + 1)
        ref = self.leaf(frame, node, Array(component))
        self.arrays[ref] = [_NULL] * size
        if init:
            for i, expr in enumerate(elements):
                self.put(ref, i, self.expr(frame, expr, depth + 1))
        return ref

    def checked(self, base, index):
        _require(base in self.arrays and type(index) is int and 0 <= index < len(self.arrays[base]),
                 "unproved array access")
        return self.arrays[base]

    def put(self, base, index, value):
        cells = self.checked(base, index)
        component = self.allocations[base][1].component
        _require(value is _NULL or isinstance(value, _REFS) and
                 (component is None or value in self.heap and self.hierarchy.accepts(self.heap[value][0].owner, component)),
                 "unproved runtime array component")
        cells[index] = value

    def location(self, frame, node, depth):
        base = self.expr(frame, _field(node, "array"), depth + 1)
        index = self.expr(frame, _field(node, "index"), depth + 1)
        return base, index

    def expr(self, frame, node, depth=0):
        kind = node.type
        if kind not in {"array_creation_expression", "array_initializer", "array_access", "update_expression"}:
            return super().expr(frame, node, depth)
        self.charge()
        _limit(depth <= 24 and node.child_count <= 132, "array expression limit exceeded")
        if kind == "array_access":
            ref, index = self.location(frame, node, depth)
            return self.checked(ref, index)[index]
        if kind == "update_expression":
            seq = parts(node)
            _require(len(seq) == 2, "unsupported counter form")
            post = seq[0].type == "identifier"
            decl = frame.binding(seq[0 if post else 1])
            old = frame.values.get(decl)
            super().effect(frame, node)
            return old if post else frame.values[decl]
        return self.new_array(frame, node, depth)

    def member(self, frame, base, name, site, *, store=False):
        if base in self.arrays:
            _require(not store and site.type == "field_access" and name.text == b"length",
                     "unsupported array member")
            return {"length": len(self.arrays[base])}, "length", "integral_type"
        return super().member(frame, base, name, site, store=store)

    def simple(self, frame, stmt):
        if stmt.type == "local_variable_declaration" and _field(stmt, "type").type == "array_type":
            for syntax in stmt.children_by_field_name("declarator"):
                self.charge()
                name = _field(syntax, "name")
                _require(frame.binding(name) == name and not syntax.child_by_field_name("dimensions"),
                         "unresolved array declaration")
                frame.values.pop(name, None)
                if value := syntax.child_by_field_name("value"):
                    ref = self.expr(frame, value)
                    _require(ref is _NULL or ref in self.arrays, "expected a known reference array")
                    frame.values[name] = ref
            return
        return super().simple(frame, stmt)

    def effect(self, frame, node):
        if node.type == "assignment_expression" and _field(node, "left").type == "array_access":
            self.charge()
            _require(_field(node, "operator").type == "=", "unsupported array update")
            ref, index = self.location(frame, _field(node, "left"), 0)
            # Java simple assignment checks the remembered location after the RHS.
            self.put(ref, index, self.expr(frame, _field(node, "right")))
            return
        return super().effect(frame, node)
