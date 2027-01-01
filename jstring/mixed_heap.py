"""The indexed and allocated object policies operate on one per-path heap."""

from .allocated_objects import _Allocated
from .direct_calls import _require
from .domain import Address
from .indexed_objects import _Indexed
from .indexed_types import declared
from .object_paths import _Class, _NULL


class MixedHeap(_Indexed, _Allocated):
    """Resolve storage operations first, then plain receiver and allocation sites.

    Both cooperative visitors use _Query's single heap, call stack, evidence
    and budgets. A storage record is never mistaken for a class allocation.
    """

    def storage_type(self, file, hint, *, created=False):
        return declared(self.index, file, hint, created=created, resolve=self.hierarchy.declared)

    def check_element_type(self, owner):
        if owner.node.type == "interface_declaration":
            self.hierarchy.check_interface(owner)
        else:
            self.metadata(owner)

    def element(self, frame, node, info, depth):
        value = self.expr(frame, node, depth)
        if value is not _NULL:
            _require(isinstance(value, Address) and value in self.heap
                     and isinstance(self.heap[value][0], _Class)
                     and self.hierarchy.accepts(self.heap[value][0].owner, info.element),
                     "unproved indexed reference assignment")
        return value
