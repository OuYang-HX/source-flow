"""Finite sets of reference identities for one control-flow graph.

Low bits distinguish a non-reference, an unknown identity and a field left
untouched on some paths. An untouched callee slot preserves the caller value.
The other bits denote formal parameters and syntactic allocation sites.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .alias_slots import Key


OTHER = 1
UNKNOWN = 2
ABSENT = 4
OBJECTS = ~(OTHER | UNKNOWN | ABSENT)


class Limit(ValueError):
    """Never publish a partial fixed point as a complete alias result."""


def bits(mask: int):
    mask &= OBJECTS
    while mask:
        bit = mask & -mask
        yield bit
        mask ^= bit


def ids(mask: int) -> list[int]:
    return [bit.bit_length() - 4 for bit in bits(mask)]


def definite(mask: int, repeated: int) -> bool:
    return bool(mask & OBJECTS) and not mask & repeated and mask.bit_count() == 1


def overlaps(a: int, b: int, parameters: int) -> bool:
    # Two distinct incoming references can already designate the same object.
    return bool(a & b & OBJECTS or (a & parameters and b & parameters)
                or (a & UNKNOWN and b & OBJECTS) or (b & UNKNOWN and a & OBJECTS))


@dataclass(slots=True)
class State:
    bindings: list[int]
    fields: dict[tuple[int, Key], int] = field(default_factory=dict)
    returned: int = OTHER
    read: int = 0
    written: int = 0
    escaped: int = 0
    events: int = 0
    calls: int = 0
    obscured: int = 0
    issues: int = 0
    sites: int = 0
    created: int = 0
    # Sparse equivalence classes for assignments like b = a where a itself
    # may designate a different allocation on every control-flow path.
    copies: dict[int, int] = field(default_factory=dict)

    def copy(self) -> State:
        return State(self.bindings.copy(), self.fields.copy(), self.returned,
                     self.read, self.written, self.escaped, self.events, self.calls,
                     self.obscured, self.issues, self.sites, self.created, self.copies.copy())

    def bind(self, slot: int, value: int, source: int | None = None):
        if slot == source:
            return
        self.bindings[slot] = value
        single = 1 << slot
        old = self.copies.get(slot, 0)
        group = 0
        if source is not None and value & OBJECTS and not value & ~OBJECTS:
            group = self.copies.get(source, 1 << source) | single
        # A rebind removes just this slot. Other members still coincide.
        for members in (old & ~single, group):
            pending = members
            while pending:
                bit = pending & -pending
                self.copies[bit.bit_length() - 1] = members
                pending ^= bit
        if not group:
            self.copies.pop(slot, None)

    def merge(self, incoming: State) -> bool:
        """Union at a join, including absent field values on either path."""
        changed = False
        for index, val in enumerate(incoming.bindings):
            old = self.bindings[index]
            if old | val != old:
                changed = True
                self.bindings[index] |= val
        # May identities grow by union. A proven copy must hold on every
        # incoming path, so its class shrinks by intersection.
        for i in tuple(self.copies):
            members = self.copies[i] & incoming.copies.get(i, 0)
            if members != self.copies[i]:
                changed = True
                if members.bit_count() < 2:
                    del self.copies[i]
                else:
                    self.copies[i] = members
        if self.fields or incoming.fields:
            # An object created in just one arm cannot have an uninitialized
            # slot on the other arm where the object does not exist at all.
            left_only = self.created & ~incoming.created
            right_only = incoming.created & ~self.created
            for key in self.fields.keys() | incoming.fields.keys():
                result = (self.fields.get(key, 0 if right_only & key[0] else ABSENT)
                          | incoming.fields.get(key, 0 if left_only & key[0] else ABSENT))
                if self.fields.get(key) != result:
                    changed = True
                    self.fields[key] = result
            self.check_size()
        for name in ("returned", "read", "written", "escaped", "events", "calls", "obscured", "issues", "sites", "created"):
            old = getattr(self, name)
            result = old | getattr(incoming, name)
            if result != old:
                changed = True
                setattr(self, name, result)
        return changed

    def check_size(self):
        if len(self.fields) > 128:
            raise Limit("alias field limit exceeded")

    def get(self, objects: int, key: Key | None) -> int:
        if key is None:
            return UNKNOWN
        out = UNKNOWN if objects & (UNKNOWN | OTHER) else 0
        for bit in bits(objects):
            out |= self.fields.get((bit, key), ABSENT)
        return out or UNKNOWN

    def reachable(self, objects: int) -> int:
        """Include nested references when a container is exposed to unknown code."""
        seen = objects & OBJECTS
        if not seen or not self.fields:
            return seen
        children = {}
        for (parent, _), child in self.fields.items():
            children[parent] = children.get(parent, 0) | (child & OBJECTS)
        pending = seen
        while pending:
            bit = pending & -pending
            fresh = children.get(bit, 0) & ~seen
            seen |= fresh
            pending = (pending ^ bit) | fresh
        return seen

    def invalidate(self, objects: int, parameters: int, key: Key | None = None):
        """Forget fields that a call or a dynamic store could overwrite."""
        if objects & parameters:
            objects |= parameters
        if key is None:
            self.obscured |= objects
        for entry in self.fields:
            base, name = entry
            if (objects & (base | UNKNOWN)) and (key is None or key == name):
                self.fields[entry] |= UNKNOWN

    def put(self, objects: int, key: Key | None, value: int, parameters: int, repeated: int):
        if key is None or objects & UNKNOWN:
            self.invalidate(objects, parameters, key)
            return
        if objects & parameters:
            # A write through one parameter may be visible through another.
            self.invalidate(objects, parameters, key)
        strong = definite(objects, repeated)
        for bit in bits(objects):
            slot = (bit, key)
            self.fields[slot] = value if strong else value | self.fields.get(slot, ABSENT)
        self.check_size()
