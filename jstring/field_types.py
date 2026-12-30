"""Validate storage for a Java field before applying a strong update."""
from __future__ import annotations

from .direct_calls import Unresolved
from .domain import Step
from .predicates import declared
from .symbols import Owner, _modifiers


class JavaFields:
    """Cache only facts obtained from the supplied snapshot's closed class index."""

    def __init__(self, resolver, *, storage_type=declared):
        self.storage_type = storage_type
        self.resolver = resolver
        self.cache = {}
        self.members = {}

    def get(self, ref, key):
        entry = ref.file, ref.site, key
        if entry not in self.cache:
            if len(self.cache) >= 4096:
                return None
            try:
                self.cache[entry] = self._field(*entry)
            except Unresolved:
                self.cache[entry] = None
        return self.cache[entry]

    def _field(self, file, site, key):
        declaration = site.parent if site.type == "identifier" else site
        hint = declaration.child_by_field_name("type")
        if (hint is None or hint.type not in {"type_identifier", "scoped_type_identifier"}
                or hint.end_byte - hint.start_byte > 256):
            return None
        index = self.resolver.types._java_index()
        caller = index.owner(file, site)
        if not isinstance(caller, Owner):
            return None
        target = index.declared_type(caller, hint.text.decode())
        if isinstance(target, Owner):
            cls, source = target.node, self.resolver._locations[target.node.parent]
        else:
            # The general dispatch index deliberately ignores nested types.
            # A plain member class inside the enclosing class is local syntax.
            body = caller.node.child_by_field_name("body")
            if not body or body.named_child_count > 256 or caller.node.child_by_field_name("type_parameters"):
                return None
            matches = [n for n in body.named_children if n.type == "class_declaration"
                       and n.child_by_field_name("name").text == hint.text]
            if len(matches) != 1:
                return None
            cls, source = matches[0], file
        if (cls.type != "class_declaration" or cls.child_by_field_name("superclass")
                or cls.child_by_field_name("interfaces") or cls.child_by_field_name("type_parameters")):
            return None
        if cls not in self.members:
            fields = {}
            body = cls.child_by_field_name("body")
            if not body or body.named_child_count > 256 or body.descendant_count > 12_000:
                return None
            for member in body.named_children:
                if member.type != "field_declaration":
                    continue
                for var in member.children_by_field_name("declarator"):
                    name = var.child_by_field_name("name")
                    if not name or name.end_byte - name.start_byte > 256:
                        return None
                    token = name.text.decode()
                    if token in fields or _modifiers(member) & {"static", "volatile", "final"}:
                        fields[token] = None
                    else:
                        kind = self.storage_type(name, "java")
                        fields[token] = (kind, Step(source, member, "field")) if kind != "unknown" else None
            self.members[cls] = fields
        return self.members[cls].get(key)
