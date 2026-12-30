"""Call summaries over abstract objects. Field tokens never leave this module's analysis."""
from __future__ import annotations

from dataclasses import dataclass

from tree_sitter import Node

from .alias_slots import FieldSlot, Key, UnboundWrite
from .alias_state import ABSENT, OTHER, UNKNOWN, OBJECTS, State, Limit, bits, overlaps
from .structure import position


# A formal reference or a short, statically named path from a formal.
Path = tuple[int, tuple[Key, ...]]
Location = tuple[str, Node]


@dataclass(slots=True)
class Summary:
    paths: dict[int, Path]
    fields: dict[tuple[int, Key], int]
    read: int
    written: int
    escaped: int
    returned: int
    repeated: int
    calls: tuple[Location, ...]
    height: int
    cost: tuple[int, int, int]


class Objects:
    """Compact, per-function bit positions. Allocation sites inside cycles are weak."""

    def __init__(self, distinct_roots=False):
        self.distinct_roots = distinct_roots
        self.projected = 0
        self.records = []
        self.locations = {}
        self.paths: dict[int, Path] = {}
        self.parameters = self.repeated = 0

    def _add(self, key, node, kind, **extra):
        if key not in self.locations:
            index = len(self.records)
            if index >= 64:
                raise Limit("alias object limit exceeded")
            self.records.append(dict(id=index, kind=kind, **position(node), **extra))
            self.locations[key] = 8 << index
        return self.locations[key]

    def parameter(self, node, index, fields=()):
        path = (index, fields)
        if len(fields) > 4:
            raise Limit("alias field depth limit exceeded")
        bit = self._add(path, node, "field" if fields else "parameter",
                        parameter=index, depth=len(fields))
        self.paths[bit] = path
        self.parameters |= bit
        if fields:
            self.projected |= bit
        return bit

    def conflicts(self, base):
        # Having separate root objects does not rule out a shared child.
        if self.distinct_roots and not base & self.projected:
            return (base & self.parameters) | self.projected
        return self.parameters

    def allocate(self, node, repeated, origin=None):
        bit = self._add((node, origin), node, "allocation" if origin is None else "call")
        if repeated:
            self.repeated |= bit
        return bit

    def load(self, state: State, objects: int, key: Key | None, site: Node) -> int:
        state.read |= objects & OBJECTS
        if key is None:
            return UNKNOWN
        result = UNKNOWN if objects & (OTHER | UNKNOWN) else 0
        for bit in bits(objects):
            if isinstance(key, FieldSlot):
                marker = UnboundWrite(key.declarator.child_by_field_name("name").text.decode())
                if any(name == marker and overlaps(bit, owner, self.conflicts(bit))
                       for owner, name in state.fields):
                    result |= UNKNOWN
                    continue
            value = state.fields.get((bit, key), ABSENT)
            if value & ABSENT:
                old = UNKNOWN
                # A previous write through another parameter may also have
                # reached this slot. In that case we cannot project its entry value.
                if (bit in self.paths and not state.obscured & (bit | UNKNOWN)
                        and not any(owner != bit and owner & self.conflicts(bit) and name == key
                                    for owner, name in state.fields)):
                    index, fields = self.paths[bit]
                    old = self.parameter(site, index, (*fields, key))
                value = (value & ~ABSENT) | old
            result |= value
        return result or UNKNOWN

    def indices(self, mask):
        return sorted({self.paths[b][0] for b in bits(mask & self.parameters)})

    def effects(self, state):
        returns = state.returned
        return dict(reads=self.indices(state.read), writes=self.indices(state.written),
                    escapes=self.indices(state.escaped),
                    returns=sorted(i for bit, (i, path) in self.paths.items() if not path and bit & returns),
                    returnsMembers=sorted({i for bit, (i, path) in self.paths.items() if path and bit & returns}),
                    returnsFresh=bool(returns & OBJECTS & ~self.parameters),
                    returnsOther=bool(returns & OTHER), returnsUnknown=bool(returns & UNKNOWN))

    def apply(self, state: State, summary: Summary, actuals: list[int], site: Node,
              repeated: bool) -> tuple[int, int]:
        """Instantiate the callee's graph in the caller before applying its writes.

        Formal paths denote objects on entry. Substitution happens first, so
        swapping fields never reads results produced by the same call.
        """
        mapping = {}

        def translate(mask):
            result = mask & (OTHER | UNKNOWN | ABSENT)
            for bit in bits(mask):
                if bit not in mapping:
                    if bit in summary.paths:
                        index, fields = summary.paths[bit]
                        value = actuals[index]
                        for key in fields:
                            value = self.load(state, value, key, site)
                    else:
                        value = self.allocate(site, repeated or summary.repeated & bit, bit)
                        state.created |= value
                    mapping[bit] = value
                result |= mapping[bit]
            return result

        writes = translate(summary.written)
        reads = translate(summary.read)
        escapes = translate(summary.escaped)
        returned = translate(summary.returned)
        # Copy only observable slots. Private scratch objects do not consume
        # a new caller identity at every call.
        needed = summary.returned | summary.escaped | sum(summary.paths)
        fields = {}
        for (parent, key), value in summary.fields.items():
            fields.setdefault(parent, []).append((key, value))
        pending = needed & OBJECTS
        updates = {}
        while pending:
            bit = pending & -pending
            pending ^= bit
            for key, value in fields.get(bit, ()):
                pending |= value & OBJECTS & ~needed
                needed |= value
                updates.setdefault(key, []).append((translate(bit), translate(value)))
        state.read |= reads & OBJECTS
        state.written |= writes & OBJECTS
        state.escaped |= escapes & OBJECTS
        if (reads | writes) & OTHER:
            raise Limit("expected object argument for field access")
        if writes & UNKNOWN:
            state.invalidate(UNKNOWN, self.parameters)
        for key, changes in updates.items():
            for i, (base, value) in enumerate(changes):
                # Two formals can denote the same actual. A summary has no
                # total order for such stores, so keep both possible results.
                conflict = any(i != j and overlaps(base, other, self.conflicts(base))
                               for j, (other, _) in enumerate(changes))
                if conflict or value & (ABSENT | UNKNOWN):
                    value = (value & ~ABSENT) | state.get(base, key)
                state.put(base, key, value, self.conflicts(base),
                          self.repeated | (base if conflict else 0))
        return returned, writes
