"""Compose C++ alias snapshots using the same caller vectors and graph budget."""
from .argument_sources import _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import parameters
from .scalar_aliases import literal_kind, trace
from .snapshot_components import _Snapshot


class ScalarSnapshot(_Snapshot):
    def literal(self, node, lang):
        # trace validates every operand. Structural provenance needs neither
        # a portable int width nor a conversion to the destination type.
        return literal_kind(node) if lang == "cpp" else None

    def prepare_roots(self, roots, argument):
        if not argument or len(self.file) > 1024 or self.unit.lang != "cpp":
            raise Unsupported("expected a complete C++ scalar argument")
        if self.callers.ev._errors:
            raise Unsupported("incomplete scalar snapshot")
        if self.call_effects is None:
            origins = trace(self.unit, roots, spend=self.spend)
        else:
            from .scalar_calls import trace_calls
            origins = trace_calls(self, roots)
        self.formals = parameters(self.unit.node, self.unit.lang)
        self.origins = dict(zip(roots, origins, strict=True))
        # Reject an unmodelled leaf before ordinary graph construction. Only
        # declarations and validated literal tokens can be terminals.
        for item in origins:
            self.alias_sites += len(item.reads) + len(item.writes) + len(item.aliases)
            if self.alias_sites > self.limits.sites:
                raise Exhausted("scalar reference evidence limit exceeded")
            if any(n not in self.formals and not self.literal(n, self.unit.lang) for n in item.leaves):
                raise Unsupported("unsupported scalar literal")

    def expand_children(self, node, row, frame):
        origin = self.origins.get(node)
        if origin is None or frame is not None:
            raise Unsupported("unresolved scalar reference")
        row["events"] = [dict(role=role, **_at(self.file, item))
                         for role, items in (("read", origin.reads), ("write", origin.writes),
                                             ("alias", origin.aliases)) for item in items]
        return "scalar-sources", [(leaf, None) for leaf in origin.leaves], None
