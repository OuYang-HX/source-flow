"""Opt-in links from a Java method to a few explicit classroom class declarations.

Keep argument evaluation in the caller's lexical class, even for a qualified
call nested inside a call to another class. Only the body switches scopes.
"""
from dataclasses import dataclass
from pathlib import PurePosixPath

from .assertion_paths import _ordinary
from .constant_members import _name
from .finite_integers import IntScalars
from .guard_values import expect
from .java_providers import build
from .model import children


@dataclass(frozen=True, slots=True, eq=False)
class _Scope:
    file: str
    owner: bytes
    names: set
    declarations: dict
    members: dict
    public: frozenset


class LinkedScalars(IntScalars):
    def __init__(self, file, unit, flow, *, providers, parents=None, **options):
        super().__init__(file, unit, flow, **options)
        method = unit.node
        ev = flow.ev
        local = ev.root_of(file)
        if parents is None:
            _ordinary(method.parent.parent, ["identifier", "class_body"], {"final", "public"})
        else:
            from .java_projected_constants import projected, verify
            verify(ev, local, providers, parents, self.spend)
        shadow = set(self.names)
        shadow.update(_name(slot) for slot, *_ in unit.bindings.locals_in_order())
        shadow.update(_name(param.child_by_field_name("name"))
                      for param in children(method.child_by_field_name("parameters")))
        self._links = {}
        self._lexical = {}
        for source, name in providers:
            if parents is None:
                # The consumer header is checked once for each supplied class.
                self.spend(local.descendant_count)
                link = build(local, ev.root_of(source), name, self.spend)
            else:
                link = projected(name)
            owner = link.owner
            expect(PurePosixPath(source.replace("\\", "/")).name == owner.decode() + ".java",
                   "ambiguous Java provider filename")
            expect(owner not in shadow and owner not in self._links, "ambiguous Java provider name")
            scope = _Scope(source, owner, {owner, *link.declarations}, link.declarations, {}, link.public)
            self._links[owner] = scope
            self._lexical.update((node, scope) for node in link.declarations.values())
        # _resolve also checks helper parameters against this set.
        self.names.update(self._links)
        self._current = self._consumer = _Scope(file, self.owner, self.names, self.declarations,
                                                self.members, frozenset())

    def _use(self, scope):
        self._current = scope
        self.owner, self.names = scope.owner, scope.names
        self.declarations, self.members = scope.declarations, scope.members

    def _check(self, expr, scope, stack, depth):
        target = self._lexical.get(stack[-1].declaration, self._consumer) if stack else self._consumer
        kind = expr.type
        if target is self._consumer and kind in {"field_access", "method_invocation"}:
            receiver = expr.child_by_field_name("object")
            if receiver and receiver.type == "identifier":
                other = self._links.get(_name(receiver))
                if other is not None:
                    expect(not stack or stack[-1].parameters is not None,
                           "cross-class initializer is outside the model")
                    key = "field" if kind == "field_access" else "name"
                    expect(_name(expr.child_by_field_name(key)) in other.public,
                           "unknown or non-public Java provider member")
                    target = other
        prior = self._current
        if target is prior:
            return super()._check(expr, scope, stack, depth)
        self._use(target)
        try:
            return super()._check(expr, scope, stack, depth)
        finally:
            self._use(prior)

    def note(self, role, node):
        super().note(role, node)
        owner = self._lexical.get(node)
        if owner is not None:
            self.proof[role, node]["file"] = owner.file
