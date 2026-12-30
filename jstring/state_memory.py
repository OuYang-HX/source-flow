"""Copy-on-write heap shapes and forward frames. Unknown effects forget contents."""
from __future__ import annotations

from dataclasses import dataclass, field, replace

from .domain import UNKNOWN, Address, Datum, WorkLimit, evidence, join, literal
from .field_types import FieldSlot

MAX_KEYS = 64
MAX_OBJECTS = 48


@dataclass(frozen=True, slots=True)
class Shape:
    kind: str
    fields: dict[str | FieldSlot, Datum]
    length: int | None = None
    steps: frozenset = frozenset()
    element: str | None = None

    def merged(self, other, widen):
        if self == other:
            return self
        if self.kind != other.kind or self.element != other.element:
            return None
        common = {key: join(old, other.fields[key], widen)
                  for key, old in self.fields.items() if key in other.fields}
        length = self.length if self.length == other.length else None
        return Shape(self.kind, common, length, evidence(self.steps, other.steps), self.element)

    def size(self):
        return literal(self.length).via(self.steps) if self.length is not None else UNKNOWN

    def write(self, key, value, *, length=None):
        if key not in self.fields and len(self.fields) >= MAX_KEYS:
            raise WorkLimit("tracked field limit exceeded")
        data = dict(self.fields)
        data[key] = value
        if length is None:
            return replace(self, fields=data)
        return replace(self, fields=data, length=length, steps=evidence(self.steps, value.steps))


@dataclass(slots=True)
class Frame:
    env: dict = field(default_factory=dict)
    heap: dict[Address, Shape] = field(default_factory=dict)
    guards: frozenset = frozenset()
    result: Datum | None = None
    losses: frozenset = frozenset()

    def copy(self):
        return Frame(dict(self.env), dict(self.heap), self.guards, self.result, self.losses)

    def merged(self, other, widen=False):
        if self == other:
            return self
        # No established binding/shape on one predecessor means no proof at
        # the join. Dropping it also handles reads before an initializer.
        env = {k: join(v, other.env[k], widen) for k, v in self.env.items() if k in other.env}
        heap = {}
        for ref, shape in self.heap.items():
            if ref in other.heap and (new := shape.merged(other.heap[ref], widen)) is not None:
                heap[ref] = new
        result = None
        if self.result is not None or other.result is not None:
            result = join(self.result or UNKNOWN, other.result or UNKNOWN, widen)
        return Frame(env, heap, evidence(self.guards, other.guards), result,
                     evidence(self.losses, other.losses))

    def allocate(self, ref, shape):
        if len(self.heap) >= MAX_OBJECTS:
            raise WorkLimit("tracked object limit exceeded")
        self.heap[ref] = shape

    def forget(self, lang, steps=()):
        if self.heap:
            self.losses = evidence(self.losses, steps)
        self.heap.clear()
        if lang == "cpp":
            # An apparently by-value argument can bind to an unknown reference.
            self.env.clear()
