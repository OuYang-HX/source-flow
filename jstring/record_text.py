"""Text partitions for direct fields of local, unescaped records."""
from tree_sitter import Node

from .decision_errors import Exhausted
from .guard_values import UNDEFINED, expect
from .guards import _MAX_DEPTH, _constant, _merge, _strip
from .object_syntax import _key
from .predicates import parts
from .scalar import _JS
from .text_choices import _TextPaths

_ACCESS = {"member_expression", "subscript_expression", "subscript", "field_access"}
_RECORDS = _ACCESS | {"dictionary", "object", "object_creation_expression"}


def _name(node, lang, field=False):
    expect(node and (node.type == "string" or
                     field and lang in _JS and node.type == "property_identifier"),
           "expected a static field name")
    key = _key(node, lang, field=field)
    expect(key is not None and key not in {"__proto__", "prototype", "constructor"},
           "unsupported field name")
    return key


class _RecordPaths(_TextPaths):
    def signature(self):
        initial = super().signature()
        if self.lang == "java":
            from .java_text_records import prepare
            self.java_sites = prepare(self)
        return initial

    # Allocations are syntax nodes, unique per row on the acyclic paths
    # admitted by arrivals(). Cells share the local environment so that a
    # branch's shallow copy isolates all subsequent replacement writes.
    def _allocate(self, node, env, active, depth):
        self.note("record allocation", node)
        if self.lang == "java":
            expect(node in self.java_sites, "unknown Java allocation")
            for key, (decl, value) in self.java_sites[node].items():
                self.spend()
                self.note("field declaration", decl)
                # Default null contributes no text rows. Writes fill only
                # the selected rows, and reads require full coverage.
                env[node, key] = {} if value is None else self.evaluate(value, env, active, depth + 1)
            return _constant(node, active)
        for pair in node.named_children:
            if pair.is_extra:
                continue
            self.spend()
            expect(pair.type == "pair", "expected direct record entries")
            key = _name(pair.child_by_field_name("key"), self.lang, field=True)
            cell = node, key
            expect(cell not in env, "duplicate record field")
            values = self.evaluate(pair.child_by_field_name("value"), env, active, depth + 1)
            expect(all(t is str for t, _ in values), "expected text fields")
            env[cell] = values
            self.note("field initializer", pair)
        return _constant(node, active)

    def _cells(self, node, env, active, depth):
        pieces = parts(node)
        dot = (self.lang in _JS and node.type == "member_expression"
               or self.lang == "java" and node.type == "field_access")
        expect((dot and len(pieces) == 3 and pieces[1].type == ".") or
               (node.type in {"subscript", "subscript_expression"} and len(pieces) == 4
                and pieces[1].type == "[" and pieces[3].type == "]"),
               "expected a direct field access")
        if self.lang == "java":
            expect(dot and pieces[2].type == "identifier", "expected a Java field")
            key = pieces[2].text
        else:
            key = _name(pieces[2], self.lang, field=dot)
        base = _strip(pieces[0])
        expect(base.type == "identifier", "expected a local record reference")
        refs = self.evaluate(base, env, active, depth + 1)
        for (sort, site), rows in refs.items():
            expect(sort is Node and (site, key) in env, "expected an initialized local field")
            yield (site, key), rows

    def _select(self, values, mask):
        self.spend(len(values))
        return {k: bits & mask for k, bits in values.items() if bits & mask}

    def evaluate(self, node, env, active, depth=0):
        if not active or node is None:
            return super().evaluate(node, env, active, depth)
        expr = _strip(node)
        if expr.type not in _RECORDS:
            values = super().evaluate(node, env, active, depth)
            expect((object, UNDEFINED) not in values, "uninitialized local")
            return values
        self.spend()
        if depth > _MAX_DEPTH or max(node.child_count, expr.child_count) > 16:
            raise Exhausted("record expression limit exceeded")
        expect(self.lang in _JS or self.lang in {"python", "java"}, "unsupported record syntax")
        if expr.type not in _ACCESS:
            return self._allocate(expr, env, active, depth)
        self.note("field read", expr)
        result = {}
        for cell, rows in self._cells(expr, env, active, depth):
            _merge(result, self._select(env[cell], rows))
        expect(sum(result.values()) == active, "incomplete record read")
        return result

    def store(self, ins, env, active):
        action = ins.action
        if action.kind != "store":
            return super().store(ins, env, active)
        expect(not ins.conditional and not action.compound and action.target.type in _ACCESS,
               "expected a direct field assignment")
        self.note("field write", action.target)
        values = self.evaluate(action.value, env, active)
        expect(all(t is str for t, _ in values), "expected a text assignment")
        for cell, rows in self._cells(action.target, env, active, 0):
            # A conditional alias can point elsewhere on the remaining rows.
            kept = self._select(env[cell], active ^ rows)
            env[cell] = _merge(kept, self._select(values, rows))
