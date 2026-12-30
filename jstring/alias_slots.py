"""Java aliases share field declaration identities across caller and callee."""
from __future__ import annotations

from dataclasses import dataclass

from .field_types import FieldSlot, JavaFields


@dataclass(frozen=True, slots=True)
class UnboundWrite:
    """A non-reference assignment with a name but no resolved declaration."""
    name: str


Key = str | FieldSlot | UnboundWrite


class JavaSlots:
    def __init__(self, index):
        # Respect the snapshot's shared direct-call index and its budget.
        # In particular, unrelated language families do not spend it.
        self.fields = JavaFields(index.resolver)

    def key(self, flow, expr, name):
        return self.fields.slot(flow, expr, name)
