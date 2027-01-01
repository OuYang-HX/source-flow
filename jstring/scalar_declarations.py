"""Demand-driven, file-local binding of simple C++ scalar signatures."""
from __future__ import annotations

from .decision_errors import Exhausted, Unsupported
from .direct_calls import DirectCalls, IndexLimit, Unresolved
from .predicates import parts
from .scalar_aliases import _check, _items, _name, _scalar


def _parameter(param):
    spec = parts(param)
    _check(param.type == "parameter_declaration" and 1 <= len(spec) <= 2)
    kind = _scalar(spec[0])
    if len(spec) == 1 or spec[1].type == "identifier":
        return kind, False
    ref = parts(spec[1])
    _check(spec[1].type in {"reference_declarator", "abstract_reference_declarator"}
           and len(ref) in (1, 2) and ref[0].text == b"&"
           and (len(ref) == 1 or ref[1].type == "identifier"))
    return kind, True


def _entry(item):
    spec = parts(item)
    static = spec and spec[0].type == "storage_class_specifier" and spec[0].text == b"static"
    if static:
        spec = spec[1:]
    body = item.type == "function_definition"
    _check((body or item.type == "declaration") and len(spec) == 3
           and spec[0].type == "primitive_type" and spec[0].text in {b"void", b"int", b"bool"}
           and spec[1].type == "function_declarator"
           and spec[2].type == ("compound_statement" if body else ";"))
    head = parts(spec[1])
    _check(len(head) == 2)
    name = _name(head[0])
    params = tuple(_parameter(p) for p in _items(head[1], "parameter_list"))
    return name, (bool(static), spec[0].text, params), body, head[0]


def _table(root):
    _check(root and root.type == "translation_unit" and not root.has_error)
    if root.child_count > 2048 or root.end_byte > 262144:
        raise IndexLimit()
    _check(not any(token in root.text for token in (b"#", b"%:", b"??", b"\\")))
    signatures, definitions, declarations, conflicts = {}, {}, {}, set()
    for item in parts(root):
        name, signature, body, ident = _entry(item)
        if signatures.setdefault(name, signature) != signature or body and name in definitions:
            conflicts.add(name)
        if body:
            definitions[name] = item
        else:
            declarations.setdefault(name, (ident, signature[2]))
    return ({k: v for k, v in definitions.items() if k not in conflicts},
            {k: v for k, v in declarations.items() if k not in conflicts and k not in definitions})


class ScalarResolver(DirectCalls):
    """Keep ordinary call caches separate. Never bind by name alone."""

    def _index(self, lang):
        return self if lang == "cpp" else super()._index(lang)

    def lookup(self, file, fn):
        if file not in self._groups:
            root = self.ev.root_of(file)
            if not root or root.descendant_count > self._max_nodes:
                raise IndexLimit()
            try:
                self._groups[file] = _table(root)
            except (Exhausted, IndexLimit):
                self._groups[file] = None
            except Unsupported:
                self._groups[file] = {}, {}
        table = self._groups[file]
        if table is None:
            raise IndexLimit()
        target = table[0].get(fn.text)
        if target is None or target.start_byte >= fn.start_byte:
            raise Unresolved("no unique preceding C++ scalar body")
        return file, target

    def prototype(self, file, fn, arity):
        """Only a unique, preceding declaration without a conflicting body."""
        table = self._groups.get(file)
        item = table[1].get(fn.text) if table else None
        if item is None or item[0].start_byte >= fn.start_byte or len(item[1]) != arity:
            return None
        return item
