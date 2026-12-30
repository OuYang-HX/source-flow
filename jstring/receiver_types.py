"""Bounded Java type and method lookup for a proven lexical receiver.

Only top-level declarations in this snapshot participate. In particular, a
wildcard is never proof that a name denotes a supplied class.
"""
from __future__ import annotations

from .direct_calls import Unresolved, _require, parameters
from .model import children, text
from .symbols import Owner, _modifiers


def simple(node):
    _require(node is not None and node.type in {"identifier", "type_identifier"}
             and node.end_byte-node.start_byte<=256 and b"\\" not in node.text,
             "expected an unescaped simple Java name")
    return text(node)


def components(node):
    """Read a dotted type or package, preserving the name nodes."""
    pieces = []
    for _ in range(16):
        if node.type in {"type_identifier","identifier"}:
            simple(node)
            return (node,*reversed(pieces))
        _require(node.type in {"field_access","scoped_type_identifier"} and node.child_count<=16,
                 "expected a qualified Java name")
        parts = children(node)
        _require(len(parts)==2,"invalid dotted name")
        simple(parts[1])
        pieces.append(parts[1])
        node = parts[0]
    raise Unresolved("receiver type nesting limit exceeded")


def _signature(method):
    # Only primitive descriptors can be compared independently of the
    # declaring file's reference-type namespace.
    parts = []
    for param in parameters(method,"java",declaration=True):
        hint = param.parent.child_by_field_name("type")
        _require(hint and hint.type in {"integral_type","boolean_type","floating_point_type"}
                 and not param.parent.child_by_field_name("dimensions"),
                 "unsupported inherited signature")
        parts.append(text(hint))
    return tuple(parts)


class Classes:
    def __init__(self,index):
        self.index = index
        self._chains = {}
        self._constructors = {}
        self._checked = {}

    def declared(self,owner,hint):
        return self.lookup(owner,components(hint))

    def lookup(self,owner,parts):
        index = self.index
        caller,root = owner.node,owner.node.parent
        name = simple(parts[0])
        _require((caller,name) not in index._nested and (root,name) not in index._static
                 and name!="var" and (root,"*") not in index._static,"uncertain receiver type")
        # A single-type import beats a declaration in another compilation
        # unit of the same package and every ordinary on-demand import.
        imported = index._imports.get((root,name),())
        package = owner.qualified_name.rpartition(".")[0]
        local = package+"."+name if package else name
        if len(parts)>1:
            _require(not imported and local not in index._types and (root,"*") not in index._imports,
                     "uncertain package qualifier")
            path = ".".join(simple(n) for n in parts)
        elif imported:
            _require(len(imported)==1,"ambiguous single-type import")
            path, = imported
            _require(path==local or not any(n.parent==root for n in index._types.get(local,())),
                     "import conflicts with a top-level declaration")
        else:
            path = local
        prefix = path.rpartition(".")[0]
        for _ in range(32):
            if not prefix:
                break
            _require(prefix not in index._types,"ambiguous package name")
            prefix = prefix.rpartition(".")[0]
        else:
            raise Unresolved("qualified name nesting limit exceeded")
        matches = index._types.get(path,())
        _require(len(matches)==1 and matches[0].type in ("class_declaration","interface_declaration")
                 and not matches[0].child_by_field_name("type_parameters"),
                 "unsupported or ambiguous receiver declaration")
        target = Owner(path,matches[0])
        if denied := index._access(owner,target,{"public"}):
            raise Unresolved(denied)
        return target

    def chain(self,target):
        if target.node in self._chains:
            return self._chains[target.node]
        result = [target]
        while result[-1].node in self.index._inherited:
            owner = result[-1]
            node = owner.node
            parent = node.child_by_field_name("superclass")
            _require(len(result)<8 and parent and parent.child_count<=16
                     and node.type=="class_declaration" and not node.child_by_field_name("interfaces"),
                     "unsupported ancestry")
            hints = children(parent)
            _require(len(hints)==1,"unsupported superclass")
            base = self.declared(owner,hints[0])
            _require(base.node.type=="class_declaration" and base not in result
                     and "final" not in _modifiers(base.node),"uncertain superclass")
            result.append(base)
        self._chains[target.node] = tuple(result)
        return self._chains[target.node]

    def created(self,owner,node):
        args = node.child_by_field_name("arguments")
        hint = node.child_by_field_name("type")
        _require(args and args.child_count<=16 and not children(args) and hint
                 and children(node)==[hint,args],"expected a simple empty constructor")
        target = self.declared(owner,hint)
        decl = target.node
        _require(decl.type=="class_declaration" and "abstract" not in _modifiers(decl),
                 "expected a concrete class")
        if decl not in self._constructors:
            body = decl.child_by_field_name("body")
            _require(body and body.child_count<=512,"constructor search limit exceeded")
            ctors = [m for m in children(body) if m.type=="constructor_declaration"]
            ctor = None
            if ctors:
                empty = [m for m in ctors if (p:=m.child_by_field_name("parameters")) and not children(p)]
                _require(len(empty)==1 and not empty[0].child_by_field_name("type_parameters")
                         and simple(empty[0].child_by_field_name("name"))==simple(decl.child_by_field_name("name")),
                         "unresolved empty constructor")
                ctor = empty[0]
            self._constructors[decl] = ctor
        ctor = self._constructors[decl]
        if ctor and (denied:=self.index._access(owner,target,_modifiers(ctor))):
            raise Unresolved(denied)
        return target

    def methods(self,target,name):
        chain = self.chain(target)
        if len(chain)==1:
            return self.index._methods.get((target.node,name),())
        signatures = {}
        count = 0
        for current in chain:
            for method in self.index._methods.get((current.node,name),()):
                count += 1
                _require(count<=32,"inherited overload limit exceeded")
                mods = _modifiers(method)
                if current!=target:
                    _require("private" not in mods and ({"public","protected"} & mods or
                             all(c.qualified_name.rpartition(".")[0]==current.qualified_name.rpartition(".")[0]
                                 for c in chain[:chain.index(current)])),
                             "uncertain inherited access")
                sig = _signature(method)
                if sig in signatures:
                    prior = signatures[sig]
                    _require(prior.parent!=method.parent and "final" not in mods
                             and ("static" in mods)==("static" in _modifiers(prior)),
                             "conflicting inherited methods")
                else:
                    signatures[sig] = method
        return list(signatures.values())

    def check_body(self,method):
        """Tree-sitter also accepts a bare return in a non-void method."""
        if method in self._checked:
            _require(self._checked[method],"empty return in non-void method")
            return
        body = method.child_by_field_name("body")
        hint = method.child_by_field_name("type")
        if not body or not hint or hint.type=="void_type":
            return
        _require(body.descendant_count<=12000,"return check limit exceeded")
        stack = [body]
        while stack:
            node = stack.pop()
            if node.type=="return_statement" and not children(node):
                self._checked[method] = False
                raise Unresolved("empty return in non-void method")
            if node.type not in {"class_body","lambda_expression","return_statement"}:
                stack.extend(node.named_children)
        self._checked[method] = True

    def dispatch(self,owner,target,allocated,method,*,value,null):
        """Select the compile-time signature first. Then resolve only that override."""
        declaring = method.parent.parent
        site = Owner(self.index._paths[declaring],declaring)
        mods = _modifiers(method)
        if denied := self.index._access(owner,site,mods):
            raise Unresolved(denied)
        if "static" in mods:
            _require(not value or declaring.type=="class_declaration",
                     "static interface method requires a type name")
        else:
            _require(value and not null and declaring.type=="class_declaration",
                     "expected an instance receiver")
            if not ({"final","private"} & mods or "final" in _modifiers(target.node)):
                _require(allocated,"overridable instance method")
                if allocated!=target:
                    name = simple(method.child_by_field_name("name"))
                    sig = _signature(method)
                    alternatives = [m for m in self.methods(allocated,name) if _signature(m)==sig]
                    _require(len(alternatives)==1 and not ({"static","private"} & _modifiers(alternatives[0])),
                             "unresolved dynamic target")
                    method, = alternatives
        _require(not method.child_by_field_name("type_parameters") and method.child_by_field_name("body"),
                 "expected one executable method declaration")
        return method
