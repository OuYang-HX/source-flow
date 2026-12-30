"""A declaration-only view of explicitly bound public Java classes.

Consider only static final int/boolean fields. Check each referenced field
initializer with the normal typed expression evaluator. Reject dependencies
outside this view. An unrelated method, mutable slot or object initializer
is not evaluated and cannot become a constant because of its current value.
"""
from pathlib import PurePosixPath
from weakref import ref

from .assertion_paths import _ordinary
from .constant_members import _name
from .decision_errors import Exhausted
from .guard_values import expect
from .java_constant_hosts import _validate
from .java_providers import Provider
from .model import children

_BAD = "unsupported constant declaration"


def verify(ev, consumer, providers, parents, spend):
    def units(bindings):
        result = []
        for source, name in bindings:
            owner = _name(name)
            expect(owner not in (b"String", b"Object") and
                   PurePosixPath(source.replace("\\", "/")).name == owner.decode() + ".java",
                   "ambiguous class name or filename")
            result.append((ev.root_of(source), name))
        return result

    providers, parents = units(providers), units(parents)
    # updated() can share roots and a shallow copy can inherit attributes.
    # Publish immutable entries only after the whole binding graph succeeds.
    saved = getattr(ev, "_java_constant_hosts", None)
    entries = saved[1] if saved is not None and saved[0]() is ev else ()
    memo = list(entries)
    _validate(consumer, providers, parents, spend, memo)
    # Providers and parents came from root_of. Only publish for a consumer
    # confirmed by this snapshot's existing reverse index (no file scan).
    roots = getattr(ev, "_trace_files", None)
    if len(memo) != len(entries) and roots is not None and ev.root_of(roots.get(consumer)) is consumer:
        ev._java_constant_hosts = ref(ev), tuple(memo)


def projected(name):
    owner = _name(name)
    members = children(name.parent.child_by_field_name("body"))
    if len(members) > 64:
        raise Exhausted("Java constant host declaration limit")
    seen, declarations, public = {owner}, {}, set()
    for item in members:
        if item.type != "field_declaration":
            continue
        fields = [c for c in children(item) if c.type == "variable_declarator"]
        for field in fields:
            key = _name(field.child_by_field_name("name"))
            expect(key not in seen, "ambiguous constant name")
            seen.add(key)
        kind = item.child_by_field_name("type")
        if not kind or kind.text not in (b"int", b"boolean") or len(fields) != 1:
            continue
        mods = item.child(0)
        if not mods or mods.type != "modifiers":
            continue
        flags = {c.type for c in mods.children}
        if not {"static", "final"} <= flags:
            continue
        access = set(_ordinary(item, [kind.type, "variable_declarator"],
                               {"public", "private", "protected", "static", "final"}))
        expect(len(access & {"public", "private", "protected"}) <= 1, _BAD)
        key = _name(fields[0].child_by_field_name("name"))
        declarations[key] = item
        if "public" in access:
            public.add(key)
    return Provider(owner, frozenset(public), declarations)
