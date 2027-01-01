"""A query-local Java member-type namespace. Top-level lookup stays with Symbols."""
from .direct_calls import _require, parameters
from .model import children
from .object_paths import _Class, _field, _kind, _limit, _name
from .symbols import Owner, _modifiers


def parent(node):
    if node.parent.type == "class_body":
        outer = node.parent.parent
        _require(outer.type == "class_declaration" and outer.parent.type == "program",
                 "only one member class level is supported")
        return outer
    _require(node.parent.type == "program", "expected a direct class declaration")
    return None


class Owners:
    def __init__(self, query, index, *, hierarchy=False):
        self.hierarchy = hierarchy
        from weakref import proxy
        self.query, self.base = proxy(query), index
        self.nested = {}

    def top(self, owner):
        outer = parent(owner.node)
        if outer is None:
            return owner
        file = self.query.flow.resolver._locations[outer.parent]
        result = self.base.owner(file, outer)
        _require(isinstance(result, Owner), "ambiguous enclosing class")
        return result

    def members(self, owner):
        top = self.top(owner)
        if top not in self.nested:
            body = _field(top.node, "body")
            _limit(body.named_child_count <= 128, "member class search limit exceeded")
            self.query.charge(1 + body.named_child_count)
            found = {}
            for item in children(body):
                if item.type != "class_declaration" and not (self.hierarchy and item.type == "interface_declaration"):
                    continue
                name = _name(_field(item, "name"))
                _require(name not in found and name != _name(_field(top.node, "name")),
                         "conflicting member names")
                found[name] = Owner(top.qualified_name+"."+name, item)
            self.nested[top] = found
        return self.nested[top]

    def owner(self, file, target):
        node = target
        while node and node.type not in ("program", "class_declaration"):
            node = node.parent
        if node and node.type == "class_declaration" and (outer := parent(node)):
            top = self.base.owner(file, outer)
            _require(isinstance(top, Owner), "unresolved enclosing type")
            inner = self.members(top).get(_name(_field(node, "name")))
            _require(inner and inner.node == node, "unresolved member class")
            return inner
        return self.base.owner(file, target)

    def declared_type(self, owner, spelling):
        top = self.top(owner)
        if spelling == _name(_field(top.node, "name")):
            return top
        inside = self.members(top)
        if spelling in inside:
            return inside[spelling]
        return self.base.declared_type(top, spelling)

    def method_group(self, *args, **kwargs):
        return self.base.method_group(*args, **kwargs)


class Layout(_Class):
    """Uninherited member declarations. Collect an initializer plan only on request."""

    def __init__(self, file, owner, *, initialize=False, hierarchy=False):
        node = owner.node
        _limit(node.descendant_count <= 8192 and len(file) <= 1024, "member owner limit exceeded")
        _require(node.type == "class_declaration" and not node.has_error
                 and not node.child_by_field_name("type_parameters") and "sealed" not in _modifiers(node)
                 and (hierarchy or not node.child_by_field_name("superclass")
                      and not node.child_by_field_name("interfaces") and "abstract" not in _modifiers(node)),
                 "unsupported class hierarchy")
        self.file, self.owner, self.enclosing = file, owner, parent(node)
        self.fields, self.constructors, self.shared, self.methods = {}, {}, {}, {}
        self.initializers = []
        for member in children(_field(node, "body")):
            if member.type == "field_declaration":
                flags = _modifiers(member)
                _require("volatile" not in flags, "volatile storage")
                for var in member.children_by_field_name("declarator"):
                    decl = _field(var, "name")
                    key = _name(decl)
                    _limit(len(self.fields)+len(self.shared) < 32, "field count limit exceeded")
                    _require(key not in self.fields and key not in self.shared, "ambiguous member")
                    value = var.child_by_field_name("value")
                    entry = decl, _kind(decl), value
                    if "static" in flags:
                        _require(initialize or value is None and "final" not in flags,
                                 "unsupported static initializer")
                        if value is not None:
                            self.initializers.append((key, value))
                        self.shared[key] = entry
                    else:
                        self.fields[key] = entry
            elif initialize and member.type == "static_initializer":
                self.initializers.append((None, member))
            elif member.type == "constructor_declaration":
                size = len(parameters(member, "java"))
                self.constructors.setdefault(size, []).append(member)
            elif member.type == "method_declaration":
                name = _name(_field(member, "name"))
                self.methods.setdefault(name, []).append(member)
            else:
                _require((member.type == "class_declaration" or hierarchy and member.type == "interface_declaration")
                         and self.enclosing is None,
                         "unsupported nesting, class initializer or member")
