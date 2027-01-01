"""Lexical catch parameters and explicit throwable identities for paired visits."""
from dataclasses import dataclass

from .arguments import _at
from .direct_calls import _require
from .exception_routes import _JAVA
from .java_heap_exceptions import _exception, _one, _parameter
from .java_transfers import Raised
from .model import children
from .object_paths import _Frame, _NULL, _field, _limit, _name


class CatchFrame(_Frame):
    handlers = None

    def binding(self, node):
        decl = super().binding(node)
        if not self.handlers or node.type != "identifier" or _name(node) not in self.handlers:
            return decl
        current = node
        for _ in range(64):
            parent = current.parent
            if parent is None or parent.type in ("constructor_declaration", "method_declaration"):
                return decl
            if parent.type == "catch_clause" and current == parent.child_by_field_name("body"):
                _, name = _parameter(parent)
                if name.text == node.text:
                    _require(decl is None or decl == name, "ambiguous exception binding")
                    return name
            current = parent
        _limit(False, "exception scope limit exceeded")


@dataclass(frozen=True, slots=True)
class Throwable:
    name: str


class AllocatedThrow(Raised):
    def __init__(self, name, stmt, ref):
        super().__init__(name, stmt)
        self.ref = ref


class CaughtReferences:
    frame_type = CatchFrame
    catch_references = True

    def allocate(self, frame, node, depth):
        hint = _field(node, "type")
        _limit(hint.end_byte - hint.start_byte <= 256, "allocation type limit exceeded")
        if hint.text.decode().removeprefix("java.lang.") not in _JAVA:
            return super().allocate(frame, node, depth)
        name = _exception(self.index, frame, hint)
        args = _field(node, "arguments")
        values = children(args)
        _require(children(node) == [hint, args] and (not values or
                 len(values) == 1 and values[0].type == "string_literal"),
                 "expected a plain exception constructor")
        return self.leaf(frame, node, Throwable(name))

    def allocation(self, ref, i, info):
        if not isinstance(info, Throwable):
            return super().allocation(ref, i, info)
        return dict(_at(ref.file, ref.site), id=i, visit=ref.visit, builtin="java.lang." + info.name,
                    context=[_at(self.sites[s], s) for s in ref.context])

    def thrown(self, frame, throw_stmt):
        ref = self.expr(frame, _one(throw_stmt))
        if ref is _NULL:
            return Raised("NullPointerException", throw_stmt)
        if isinstance(ref, Raised):
            return ref
        info = self.allocations[ref][1] if ref in self.allocations else None
        _require(isinstance(info, Throwable), "unproved thrown object")
        return AllocatedThrow(info.name, throw_stmt, ref)

    def bind_catch(self, frame, clause, raised):
        _require(isinstance(frame, CatchFrame), "unresolved exception scope")
        _, name = _parameter(clause)
        if frame.handlers is None:
            frame.handlers = set()
        frame.handlers.add(_name(name))
        # An implicit JVM failure can be rethrown. Its synthetic exception
        # is never counted as an observed source allocation.
        frame.values[name] = raised.ref if isinstance(raised, AllocatedThrow) else raised
        self.event(frame, clause, "catch", raised.name)
