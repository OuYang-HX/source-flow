"""Conservative lookup in a supplied set of top-level Java declarations.

The caller resolves locals before bare fields, then evaluates any initializer
or return expression in the *declaring* owner. No Java code is executed.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from functools import cached_property

from tree_sitter import Node

from .model import children, text

_TYPES = {"class_declaration", "interface_declaration"}
_DECLARATIONS = _TYPES | {"record_declaration", "enum_declaration", "annotation_type_declaration"}


@dataclass(frozen=True, slots=True)
class Owner:
    qualified_name: str
    node: Node
    # Name resolution depends on the referencing member, even within one type.
    _member: Node | None = field(default=None, compare=False, repr=False)

    @property
    def in_field(self) -> bool:
        return self._member is not None and self._member.type in {"field_declaration", "constant_declaration"}


def _name(node: Node) -> str:
    return text(node.child_by_field_name("name"))


def _path(node: Node) -> str:
    """Read a package or import name, ignoring whitespace and comments."""
    part = next(c for c in children(node) if c.type in ("identifier", "scoped_identifier"))
    names = []
    while part.type == "scoped_identifier":
        names.append(_name(part))
        part = part.child_by_field_name("scope")
    return ".".join([text(part), *reversed(names)])


def _modifiers(node: Node) -> set[str]:
    return {token.type for c in children(node) if c.type == "modifiers" for token in c.children}


def _bindings(member: Node) -> tuple[set[str], set[str]]:
    """Overapproximate bindings within a member to reject object receivers."""
    names, patterns = set(), set()
    stack = [member]
    while stack:
        node = stack.pop()
        if node.type in _DECLARATIONS or node.type in {
            "variable_declarator", "formal_parameter", "catch_formal_parameter",
            "resource", "enhanced_for_statement",
        }:
            if name := node.child_by_field_name("name"):
                names.add(text(name))
        elif node.type in {"inferred_parameters", "lambda_expression", "type_parameter"}:
            names.update(text(c) for c in children(node) if c.type in {"identifier", "type_identifier"})
        elif node.type == "instanceof_expression":
            if name := node.child_by_field_name("name"):
                patterns.add(text(name))
        elif node.type in {"type_pattern", "record_pattern_component"}:
            patterns.update(text(c) for c in children(node) if c.type == "identifier")
        stack.extend(children(node))
    return names | patterns, patterns


class Symbols:
    def __init__(self, roots: dict[str, Node], *, incomplete=False):
        self._roots = roots
        self._incomplete = incomplete
        self._types = defaultdict(list)
        self._paths = {}
        self._inherited = set()
        self._imports = defaultdict(set)
        self._static = defaultdict(set)
        self._fields = defaultdict(list)
        self._methods = defaultdict(list)
        self._signatures: dict[Node, tuple[Owner, tuple[str, ...], Node]] = {}
        self._nested = set()
        self._locals = {}
        for root in roots.values():
            if root.has_error:
                self._incomplete = True
                continue
            package = ""
            for decl in children(root):
                if decl.type == "package_declaration":
                    package = _path(decl) + "."
                elif decl.type == "import_declaration":
                    self._index_import(root, decl)
                elif decl.type in _DECLARATIONS:
                    path = package + _name(decl)
                    self._types[path].append(decl)
                    self._paths[decl] = path
                    if decl.type in _TYPES:
                        self._index_members(decl)

    @cached_property
    def declaration_cost(self) -> int:
        """Count the stored names, including every competitor for a lookup.

        No method bodies, resolution results or query-specific locals. Repeated
        windows reuse this scalar and the same complete declaration tables.
        """
        entries = sum(map(len, self._fields.values())) + sum(map(len, self._methods.values()))
        imports = sum(map(len, self._imports.values())) + sum(map(len, self._static.values()))
        return len(self._roots) + len(self._paths) + len(self._nested) + len(self._inherited) + entries + imports

    @cached_property
    def locations(self) -> dict[Node, str]:
        return {root: filename for filename, root in self._roots.items()}

    def _index_import(self, root: Node, decl: Node) -> None:
        path = _path(decl)
        base, _, name = path.rpartition(".")
        wildcard = any(c.type == "asterisk" for c in children(decl))
        if any(c.type == "static" for c in decl.children):
            self._static[root, "*" if wildcard else name].add(path if wildcard else base)
        elif not wildcard:
            self._imports[root, name].add(path)
        else:
            self._imports[root, "*"].add(path)

    def _index_members(self, decl: Node) -> None:
        if any(c.type in {"superclass", "super_interfaces", "extends_interfaces"} for c in children(decl)):
            self._inherited.add(decl)
        if params := decl.child_by_field_name("type_parameters"):
            self._nested.update((decl, name) for name in _bindings(params)[0])
        for member in children(decl.child_by_field_name("body")):
            if member.type in {"field_declaration", "constant_declaration"}:
                for var in member.children_by_field_name("declarator"):
                    self._fields[decl, _name(var)].append(var)
            elif member.type == "method_declaration":
                self._methods[decl, _name(member)].append(member)
            elif member.type in _DECLARATIONS:
                self._nested.add((decl, _name(member)))

    def _member_bindings(self, owner: Owner) -> tuple[set[str], set[str]]:
        member = owner._member
        if member is None:
            return set(), set()
        if member not in self._locals:
            self._locals[member] = _bindings(member)
        return self._locals[member]

    def owner(self, file: str, target: Node) -> Owner | str:
        root = self._roots.get(file)
        member = None
        node = target
        while node is not None:
            if node.type in _DECLARATIONS:
                if node.type not in _TYPES or node.parent != root or node not in self._paths:
                    break
                path = self._paths[node]
                if len(self._types[path]) != 1:
                    return "ambiguous declaring type"
                return Owner(path, node, member)
            if node.type in {"class_body", "interface_body"}:
                if node.parent.type not in _TYPES:
                    break
            elif node.parent and node.parent.type in {"class_body", "interface_body"}:
                member = node
            node = node.parent
        return "unsupported enclosing type"

    def _candidates(self, owner: Owner, name: str) -> set[str]:
        matches = self._imports.get((owner.node.parent, name), set())
        local = owner.qualified_name.rpartition(".")[0]
        path = f"{local}.{name}" if local else name
        return matches | {path} if path in self._types else matches

    def _resolve(self, owner: Owner, qualifier: str | None, name: str) -> Owner | str:
        node, root = owner.node, owner.node.parent
        if node in self._inherited:
            return "unsupported inheritance"
        if (root, "*") in self._static:
            return "unsupported static wildcard import"
        if qualifier is None:
            imported = self._static.get((root, name))
            if not imported:
                return owner
            if len(imported) != 1 or (node, name) in self._fields or (node, name) in self._methods:
                return "ambiguous static import"
            path = next(iter(imported))
        else:
            first, dot, _ = qualifier.partition(".")
            if not all(part.replace("$", "_").isidentifier() for part in qualifier.split(".")):
                return "unsupported receiver"
            if (first in self._member_bindings(owner)[0] or (node, first) in self._fields
                    or (node, first) in self._nested or (root, first) in self._static):
                return "shadowed or ambiguous receiver"
            candidates = self._candidates(owner, first)
            if dot:
                if candidates or (root, "*") in self._imports:
                    return "ambiguous package name"
                path = qualifier
            elif len(candidates) == 1:
                path = next(iter(candidates))
            else:
                return "unresolved or ambiguous type"
        prefix = path.rpartition(".")[0]
        while prefix:
            if prefix in self._types:
                return "ambiguous package name"
            prefix = prefix.rpartition(".")[0]
        matches = self._types.get(path, ())
        if len(matches) != 1 or matches[0].type not in _TYPES:
            return "unresolved or ambiguous type"
        if matches[0] in self._inherited:
            return "unsupported inheritance"
        return Owner(path, matches[0])

    def is_jdk_builder(self, owner: Owner, spelling: str) -> bool:
        """Recognize only unambiguous uses of the standard builder type."""
        return self._jdk_type(owner, spelling, "StringBuilder")

    def _jdk_type(self, owner: Owner, spelling: str, simple: str) -> bool:
        node, root = owner.node, owner.node.parent
        path = "java.lang." + simple
        if spelling not in {simple, path}:
            return False
        first = spelling.partition(".")[0]
        if (node in self._inherited or (node, first) in self._nested
                or first in self._member_bindings(owner)[0]
                or (root, first) in self._static or (root, "*") in self._static
                or self._imports.get((root, "*"), set()) - {"java.lang"}):
            return False
        if path in self._types:
            return False
        candidates = self._candidates(owner, first)
        if first == "java":
            return not candidates and "java" not in self._types and "java.lang" not in self._types
        return candidates <= {path}

    def declared_type(self, owner: Owner, spelling: str) -> Owner | str:
        """Resolve a simple, non-generic declaration for exact type comparisons."""
        if self._jdk_type(owner, spelling, "String"):
            return "java.lang.String"
        if (owner.node.parent, "*") in self._imports:
            return "unsupported wildcard type import"
        target = self._resolve(owner, spelling, "")
        if isinstance(target, Owner) and target.node.child_by_field_name("type_parameters"):
            return "unsupported generic type"
        return target

    def static_competitor(self, owner: Owner, name: str) -> bool:
        root = owner.node.parent
        return (root, "*") in self._static or (root, name) in self._static

    def unambiguous_local_receiver(self, owner: Owner, spelling: str) -> bool:
        """A new instance lookup must not reinterpret a shadowed class or field."""
        node, root = owner.node, owner.node.parent
        return (not self._candidates(owner, spelling) and (node, spelling) not in self._nested
                and (node, spelling) not in self._fields and (root, spelling) not in self._static
                and (root, "*") not in self._static and (root, "*") not in self._imports)

    def external_type(self, owner: Owner, spelling: str, expected: str):
        """Resolve external source names under a closed class/import namespace."""
        node,root = owner.node,owner.node.parent
        first = spelling.partition(".")[0]
        if (self._incomplete or node in self._inherited or (node,first) in self._nested
                or (node,first) in self._fields or first in self._member_bindings(owner)[0]
                or (root,first) in self._static or (root,"*") in self._static or (root,"*") in self._imports):
            return None
        names = self._candidates(owner,first)
        if "." in spelling:
            if names:
                return None
            name,via = spelling,"qualified"
        elif len(names)==1 and names==self._imports.get((root,first)):
            name,via = next(iter(names)),"import"
        elif not names and expected=="java.lang."+first:
            name,via = expected,"java.lang"
        else:
            return None
        # A local declaration can change the interpretation of a package prefix.
        parts = name.split(".")
        if len(parts)>8 or any(".".join(parts[:i]) in self._types for i in range(1,len(parts)+1)):
            return None
        return name,via

    def is_util_collection(self, owner: Owner, spelling: str) -> bool:
        return self.is_util_type(owner, spelling, {"ArrayList", "HashMap"})

    def is_util_type(self, owner: Owner, spelling: str, allowed) -> bool:
        """Only explicit java.util imports or an unshadowed full spelling."""
        simple = spelling.rpartition(".")[2]
        path = "java.util." + simple
        if simple not in allowed or spelling not in {simple, path}:
            return False
        node, root = owner.node, owner.node.parent
        first = spelling.partition(".")[0]
        if (node in self._inherited or path in self._types or (node, first) in self._nested
                or (node, first) in self._fields or first in self._member_bindings(owner)[0]
                or (root, first) in self._static or (root, "*") in self._static or (root, "*") in self._imports):
            return False
        candidates = self._candidates(owner, first)
        if spelling == path:
            return not candidates and "java" not in self._types and "java.util" not in self._types
        return self._imports.get((root, first)) == candidates == {path}

    def _string(self, owner: Owner, declaration: Node) -> bool:
        kind = text(declaration.child_by_field_name("type"))
        if declaration.child_by_field_name("dimensions"):
            return False
        if kind == "java.lang.String":
            return not self._candidates(owner, "java") and (owner.node, "java") not in self._nested
        return (kind == "String" and self._candidates(owner, "String") <= {"java.lang.String"}
                and (owner.node, "String") not in self._nested
                and (owner.node.parent, "String") not in self._static)

    def primitive_literal(self, method: Node, reference: Node) -> Node | None:
        """An unqualified, unbound read of a literal declared on this very class."""
        if (method.type != "method_declaration" or method.parent.type != "class_body"
                or reference.type != "identifier" or reference.end_byte - reference.start_byte > 256):
            return None
        cls = method.parent.parent
        path = self._paths.get(cls)
        if not path or len(self._types[path]) != 1 or cls.type != "class_declaration":
            return None
        name = text(reference)
        fields = self._fields.get((cls, name), ())
        if len(fields) != 1:
            return None
        var = fields[0]
        decl = var.parent
        if (decl.type != "field_declaration" or var.child_by_field_name("dimensions")
                or decl.end_byte - decl.start_byte > 4096 or decl.child_count > 64
                or not {"static", "final"} <= _modifiers(decl)):
            return None
        value = var.child_by_field_name("value")
        hint = decl.child_by_field_name("type")
        if not value or not hint or value.end_byte - value.start_byte > 16:
            return None
        if not ((hint.text == b"boolean" and value.type in {"true", "false"})
                or (hint.text == b"int" and value.type == "decimal_integer_literal" and value.text.isdigit())):
            return None
        # The immediate class's field hides inherited names. A local, catch
        # parameter or pattern variable can in turn hide that field.
        if name in self._member_bindings(Owner(path, cls, method))[0]:
            return None
        return value

    def _access(self, owner, target, modifiers):
        """JLS 6.6 for top-level, non-inheriting owners in the supplied sources."""
        if owner.node == target.node:
            return None
        if self._incomplete and owner.node.parent != target.node.parent:
            return "incomplete Java declaration context"
        if "private" in modifiers:
            return "inaccessible private member"
        if owner.qualified_name.rpartition(".")[0] == target.qualified_name.rpartition(".")[0]:
            return None
        if "public" not in _modifiers(target.node):
            return "inaccessible Java type"
        if "public" not in modifiers and target.node.type != "interface_declaration":
            return "inaccessible Java member"
        return None

    def field(self, owner: Owner, qualifier: str | None, name: str) -> tuple[Owner, Node] | str:
        target = self._resolve(owner, qualifier, name)
        if isinstance(target, str):
            return target
        # Pattern bindings can also occur inside a field initializer or a
        # single return expression, outside the caller's local flow analysis.
        if qualifier is None and name in self._member_bindings(owner)[1]:
            return "field shadowed by pattern"
        fields = self._fields.get((target.node, name), ())
        if len(fields) != 1:
            return "unresolved or ambiguous field"
        var = fields[0]
        decl = var.parent
        modifiers = _modifiers(decl)
        if denied := self._access(owner, target, modifiers):
            return denied
        if decl.type != "constant_declaration" and not {"static", "final"} <= modifiers:
            return "field is not static final"
        value = var.child_by_field_name("value")
        if not self._string(target, decl) or var.child_by_field_name("dimensions") or value is None:
            return "expected initialized String field"
        return Owner(target.qualified_name, target.node, decl), value

    def method_group(self, owner: Owner, qualifier: str | None, name: str, *,
                     receiver: Owner | None = None) -> tuple[Owner, list[Node]] | str:
        """Keep overload candidates together until the caller can prove a signature."""
        target = receiver or self._resolve(owner, qualifier, name)
        if isinstance(target, str):
            return target
        if owner.node in self._inherited or target.node in self._inherited:
            return "unsupported inheritance"
        return target, self._methods.get((target.node, name), [])

    def _unique_method(
        self, owner: Owner, qualifier: str | None, name: str
    ) -> tuple[Owner, Node] | str:
        group = self.method_group(owner, qualifier, name)
        if isinstance(group, str):
            return group
        target, methods = group
        if len(methods) != 1:
            return "unresolved or overloaded method"
        return target, methods[0]

    def direct_method(self, owner: Owner, qualifier: str | None, name: str) -> Node | str:
        """Allow static calls and non-overridable calls on the current instance."""
        match = self._unique_method(owner, None if qualifier == "this" else qualifier, name)
        if isinstance(match, str):
            return match
        target, method = match
        return self.check_direct(owner, qualifier, target, method)

    def check_direct(self, owner: Owner, qualifier: str | None, target: Owner, method: Node,
                     *, instance: bool = False) -> Node | str:
        """Validate a unique target, including dispatch and enclosing context."""
        if method.child_by_field_name("type_parameters") or not method.child_by_field_name("body"):
            return "unsupported Java method declaration"
        modifiers = _modifiers(method)
        if denied := self._access(owner, target, modifiers):
            return denied
        if "static" in modifiers:
            return method if qualifier != "this" and not instance else "unsupported static receiver"
        if instance:
            if target.node.type != "class_declaration":
                return "unsupported instance type"
            if not modifiers & {"private", "final"} and "final" not in _modifiers(target.node):
                return "overridable instance method"
            return method
        if (qualifier not in {None, "this"} or target.node != owner.node
                or owner.node.type != "class_declaration"):
            return "expected current instance"
        caller = owner._member
        if (caller is None or caller.type not in {
                "method_declaration", "constructor_declaration", "field_declaration", "block"
        } or "static" in _modifiers(caller)):
            return "expected instance context"
        if not modifiers & {"private", "final"} and "final" not in _modifiers(owner.node):
            return "overridable instance method"
        return method

    def method(
        self, owner: Owner, qualifier: str | None, name: str, arity: int
    ) -> tuple[Owner, tuple[str, ...], Node] | str:
        match = self._unique_method(owner, qualifier, name)
        if isinstance(match, str):
            return match
        target, method = match
        # Resolution above is caller-specific. Only the verified declaration
        # and its return expression are reusable across calls in this snapshot.
        modifiers = _modifiers(method)
        if denied := self._access(owner, target, modifiers):
            return denied
        cached = self._signatures.get(method)
        if cached is not None:
            return cached if len(cached[1]) == arity else "unsupported String signature"
        if "static" not in modifiers or method.child_by_field_name("type_parameters"):
            return "expected non-generic static method"
        params = children(method.child_by_field_name("parameters"))
        if len(params) != arity or not self._string(target, method) or any(
            p.type != "formal_parameter" or not self._string(target, p) for p in params
        ):
            return "unsupported String signature"
        body = method.child_by_field_name("body")
        statements = children(body) if body else []
        if len(statements) != 1 or statements[0].type != "return_statement":
            return "expected a single return statement"
        values = children(statements[0])
        if len(values) != 1:
            return "expected return expression"
        signature = Owner(target.qualified_name, target.node, method), tuple(map(_name, params)), values[0]
        if len(self._signatures) < 1024:
            self._signatures[method] = signature
        return signature
