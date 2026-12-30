"""Check one explicit, snapshot-bound module convention at a time.

This is a lexical check over ordinary top-level Python functions or Java
static methods in one class per file. The caller supplies every role and
restriction. Names, paths, implementation text and runtime behavior do not
establish a business role. See evaluation/quality/architecture.md.
"""
from __future__ import annotations

from functools import cached_property
from hashlib import sha256

from .callers import Callers
from .direct_calls import Unresolved, parameters
from .inspection import Inspector
from .ir import contains
from .structure import CALLS, FUNCTIONS, _walk, position
from .typed_calls import TypedCalls

_FILES = 32
_NODES = 32_768
_BYTES = 1_048_576
_DEFINITIONS = 64
_SITES = 64
_KEYS = {
    "layer-count": {"layers", "minimum", "maximum"},
    "dependencies": {"source", "allowed"},
    "documented-calls": {"caller", "documented"},
    "required-calls": {"caller", "component"},
    "component-paths": {"caller", "targets"},
    "component-routes": {"caller", "targets"},
    "manager": {"manager", "operations"},
    "resource-sites": {"resource", "caller", "operations", "maximum"},
    "single-layer": {"target", "layers"},
    "adapter-placement": {"modules", "adapters", "ordinary"},
}


class _Unknown(Exception):
    """Only stable, source-free diagnostics may cross the public boundary."""


def _require(condition, reason):
    if not condition:
        raise _Unknown(reason)


def _number(value):
    return type(value) is int and 0 <= value < 1 << 31


def _items(value, limit, *, empty=False):
    _require(type(value) in (tuple, list) and (empty or value) and len(value) <= limit,
             "invalid or excessive contract list")
    return value


def _children(node):
    return [n for n in node.named_children if not n.is_extra]


def _members(root, lang):
    if lang == "python":
        members = [n for n in _children(root) if n.type not in {"import_statement", "import_from_statement"}]
        _require(all(n.type == "function_definition" for n in members), "unsupported Python module")
    else:
        classes = [n for n in _children(root) if n.type not in {"package_declaration", "import_declaration"}]
        _require(len(classes) == 1 and classes[0].type == "class_declaration"
                 and not any(classes[0].child_by_field_name(k) for k in
                             ("superclass", "interfaces", "type_parameters")), "expected one plain Java class")
        members = _children(classes[0].child_by_field_name("body"))
        for method in members:
            _require(method.type == "method_declaration" and any(
                token.type == "static" for mod in method.named_children if mod.type == "modifiers"
                for token in mod.children), "expected static Java methods only")
    _require(members, "module has no ordinary definitions")
    for member in members:
        try:
            parameters(member, lang)
        except Unresolved:
            raise _Unknown("unsupported function signature") from None
    return set(members)


class Architecture:
    """A bounded catalogue and a lazy direct-call index for one Inspector.

    A document has version 1, snapshot equal to this instance's snapshot
    identifier, one kind, and exactly the fields for that kind. A reference
    is (file, start, end) for the complete declaration, in UTF-8 bytes.
    """

    def __init__(self, view: Inspector, *, max_files=_FILES, max_nodes=_NODES, max_calls=_SITES):
        if not isinstance(view, Inspector):
            raise TypeError("expected an Inspector")
        if any(not _number(n) or n > cap for n, cap in
               ((max_files, _FILES), (max_nodes, _NODES), (max_calls, _SITES))):
            raise ValueError("invalid architecture budget")
        self._view = view
        self._files, self._definitions, self._sites = {}, {}, []
        self._failure = self._snapshot = None
        try:
            self._snapshot = self._catalogue(max_files, max_nodes, max_calls)
        except _Unknown as exc:
            self._failure = str(exc)
        except (ValueError, RecursionError):
            self._failure = "architecture syntax index unavailable"

    @property
    def snapshot(self):
        """Version of the complete manifest, or None for an unsupported scope."""
        return self._snapshot

    def _catalogue(self, max_files, max_nodes, max_calls):
        ev = self._view.evaluator
        files = ev.files()
        _require(0 < len(files) <= max_files, "empty or excessive module set")
        _require(all(type(f) is str and 0 < len(f) <= 512 for f in files), "unsupported module key")
        self._lang = ev.language_of(files[0])
        _require(self._lang in {"java", "python"} and all(ev.language_of(f) == self._lang for f in files),
                 "expected a single supported language")
        digest, remaining = sha256(), _BYTES
        for file in sorted(files):
            root = ev.root_of(file)
            _require(root is not None, "module source unavailable")
            # Hash the original bytes, including leading whitespace and Java
            # line endings that may have been normalized for parsing.
            source = ev._data[file]
            remaining -= len(source)
            max_nodes -= root.descendant_count
            _require(remaining >= 0 and max_nodes >= 0, "module input limit exceeded")
            for data in (file.encode(), self._lang.encode(), source):
                digest.update(len(data).to_bytes(8, "big"))
                digest.update(data)
            self._files[file] = len(source)
            members = _members(root, self._lang)
            _require(len(members) + len(self._definitions) <= _DEFINITIONS, "declaration limit exceeded")
            for node in members:
                self._definitions[file, *node.byte_range] = node
            for node, owner in _walk(root, root.descendant_count):
                _require(node.type not in FUNCTIONS or node in members, "nested function outside module model")
                _require(node.type not in {"method_reference", "wildcard_import", "yield", "class_definition",
                                           "interface_declaration", "record_declaration", "enum_declaration",
                                           "annotation_type_declaration"}
                         and (node.type != "class_declaration" or node.parent == root),
                         "unsupported module syntax")
                if node.type in CALLS:
                    _require(len(self._sites) < max_calls, "architecture call limit exceeded")
                    _require(node.type in {"call", "method_invocation"} and owner in members
                             and contains(owner.child_by_field_name("body"), node),
                             "unsupported call context")
                    self._sites.append((file, owner, node))
        return digest.hexdigest()

    @cached_property
    def _edges(self):
        """Resolve once. Keep the complement as actual unresolved site spans."""
        view = self._view
        try:
            resolver = view._resolver or TypedCalls(view.evaluator, unit_for=view._unit)
            callers = view._callers or Callers(view.evaluator, resolver, view._unit,
                                               max_files=_FILES, max_nodes=_NODES, max_calls=_SITES)
            if callers.ev is not view.evaluator:
                return None
            index = callers.index(self._lang)
        except (ValueError, RecursionError):
            return None
        resolved = {}
        for (file, definition), incoming in index.calls.items():
            ref = file, *definition.byte_range
            if self._definitions.get(ref) != definition:
                return None
            for entry in incoming:
                key = entry.file, entry.owner, entry.site
                if key in resolved:
                    return None
                resolved[key] = ref
        edges = []
        for file, owner, site in self._sites:
            target = resolved.pop((file, owner, site), None)
            edges.append(((file, *owner.byte_range), site, target))
        return None if resolved else edges

    def _module(self, value):
        _require(type(value) is str and len(value) <= 512 and value in self._files,
                 "module outside contract scope")
        return value

    def _modules(self, items, *, empty=False):
        files = {self._module(f) for f in _items(items, _FILES, empty=empty)}
        _require(len(files) == len(items), "duplicate module in contract")
        return files

    def _layers(self, mapping):
        _require(type(mapping) is dict and len(mapping) == len(self._files), "incomplete layer map")
        for file, level in mapping.items():
            self._module(file)
            _require(_number(level) or type(level) is str and level == "utility", "invalid layer label")
        return mapping

    def _ref(self, value):
        _require(len(_items(value, 3)) == 3, "invalid declaration reference")
        file, start, end = value
        ref = self._module(file), start, end
        _require(_number(start) and _number(end) and ref in self._definitions,
                 "expected an exact function declaration")
        return ref

    def _refs(self, items, *, empty=False):
        refs = {self._ref(v) for v in _items(items, _DEFINITIONS, empty=empty)}
        _require(len(refs) == len(items), "duplicate declaration in contract")
        return refs

    def _at(self, ref):
        return dict(file=ref[0], **position(self._definitions[ref]))

    def _placement(self, doc, definitions):
        modules = self._modules(doc["modules"])
        adapters, ordinary = self._refs(doc["adapters"]), self._refs(doc["ordinary"])
        _require(adapters.isdisjoint(ordinary) and (adapters | ordinary) == self._definitions.keys(),
                 "roles must partition all definitions")
        for ref in sorted(self._definitions):
            adapter = ref in adapters
            definitions.append(dict(self._at(ref), role="adapter" if adapter else "ordinary",
                                    outside=(ref[0] in modules) != adapter))
        return sum(entry["outside"] for entry in definitions)

    def _documented_calls(self, doc, definitions, sites):
        """Check one declaration's direct targets against a supplied design list.

        Documented but absent calls do not violate completeness. A missing
        resolution prevents a negative claim for unseen listed targets.
        """
        owner = self._ref(doc["caller"])
        known = self._refs(doc["documented"], empty=True)
        edges = self._edges
        _require(edges is not None, "direct call index unavailable")
        definitions.append(dict(self._at(owner), role="caller"))
        seen = set()
        pending = False
        for caller, site, callee in edges:
            if caller != owner:
                continue
            if callee is None:
                pending, role = True, "unresolved"
            else:
                seen.add(callee)
                role = "documented" if callee in known else "undocumented"
            sites.append(dict(position(site), file=caller[0], caller=self._at(caller),
                              target=self._at(callee) if callee else None, role=role))
        for ref in sorted(known):
            role = "observed" if ref in seen else "uncertain" if pending else "unobserved"
            definitions.append(dict(self._at(ref), role=role))
        missing = seen - known
        return len(missing), bool(missing)

    def _calls(self, doc, definitions, sites):
        kind = doc["kind"]
        maximum = 0
        if kind == "dependencies":
            source = self._module(doc["source"])
            allowed = self._modules(doc["allowed"], empty=True)
            _require(source not in allowed, "expected other modules in dependency list")
        elif kind == "single-layer":
            layers = self._layers(doc["layers"])
            target = self._ref(doc["target"])
            definitions.append(dict(self._at(target), role="target"))
            maximum = 1
        else:
            operations = self._refs(doc["operations"])
            definitions.extend(dict(self._at(ref), role="operation") for ref in sorted(operations))
            if kind == "manager":
                manager = self._module(doc["manager"])
                _require(all(ref[0] != manager for ref in operations), "expected separate data operations")
            else:
                resource = self._module(doc["resource"])
                _require(all(ref[0] == resource for ref in operations), "expected one declared resource")
                owner = self._ref(doc["caller"])
                definitions.append(dict(self._at(owner), role="caller"))
                maximum = doc["maximum"]
                _require(_number(maximum), "invalid site maximum")

        edges = self._edges
        _require(edges is not None, "direct call index unavailable")
        distinct, count = set(), 0
        for caller, site, callee in edges:
            file = caller[0]
            if kind == "dependencies" and file != source:
                continue
            if kind == "resource-sites" and caller != owner:
                continue
            if kind == "single-layer" and layers[file] == "utility":
                continue
            if callee is None:
                role = "unresolved"
            elif kind == "dependencies":
                if callee[0] == file:
                    continue
                role = "allowed" if callee[0] in allowed else "outside"
                if role == "outside":
                    distinct.add(callee[0])
            elif kind == "single-layer":
                if callee != target:
                    continue
                role = "counted"
                distinct.add(layers[file])
            elif callee not in operations:
                continue
            elif kind == "manager":
                role = "allowed" if file == manager else "outside"
                count += int(role == "outside")
            else:
                role = "counted"
                count += 1
            sites.append(dict(position(site), file=file, caller=self._at(caller),
                              target=self._at(callee) if callee else None, role=role))
        if kind in {"dependencies", "single-layer"}:
            count = len(distinct)
        return count, count > maximum

    def describe(self, contract: dict | None) -> dict:
        """Return a fresh, source-free decision limited to this declared scope."""
        try:
            if self._failure:
                raise _Unknown(self._failure)
            _require(type(contract) is dict and 0 < len(contract) <= 7, "expected an explicit contract")
            kind = contract.get("kind")
            _require(type(kind) is str and len(kind) <= 32 and kind in _KEYS, "unknown architecture check")
            _require(contract.keys() == _KEYS[kind] | {"version", "snapshot", "kind"},
                     "unexpected or missing contract fields")
            _require(type(contract["version"]) is int and contract["version"] == 1,
                     "unsupported contract version")
            _require(type(contract["snapshot"]) is str and contract["snapshot"] == self.snapshot,
                     "contract belongs to another snapshot")
            definitions, sites = [], []
            if kind == "layer-count":
                layers = self._layers(contract["layers"])
                lo, hi = contract["minimum"], contract["maximum"]
                _require(_number(lo) and _number(hi) and lo <= hi, "invalid layer interval")
                count = len(set(layers.values()) - {"utility"})
                deviation = not lo <= count <= hi
            elif kind == "component-routes":
                from .component_routes import describe
                return describe(self, self._ref(contract["caller"]), self._refs(contract["targets"]))
            elif kind == "component-paths":
                from .component_paths import describe
                return describe(self, self._ref(contract["caller"]), self._refs(contract["targets"]))
            elif kind == "required-calls":
                from .required_calls import describe
                return describe(self, self._ref(contract["caller"]), self._ref(contract["component"]))
            elif kind == "documented-calls":
                count, deviation = self._documented_calls(contract, definitions, sites)
            elif kind == "adapter-placement":
                count = self._placement(contract, definitions)
                deviation = count > 0
            else:
                count, deviation = self._calls(contract, definitions, sites)
        except _Unknown as exc:
            return dict(kind="architecture", check=None, status="unknown", complete=False,
                        reasons=[str(exc)], observed=None, modules=[], definitions=[], sites=[])

        # Additional unresolved calls can only increase these counts. Preserve
        # any positive witness without claiming the reported count is final.
        incomplete = any(s["target"] is None for s in sites)
        status = "deviation" if deviation else "unknown" if incomplete else "conforms"
        return dict(kind="architecture", check=kind, status=status, complete=not incomplete,
                    reasons=["unresolved direct call in scope"] if incomplete else [],
                    observed=None if status == "unknown" else count,
                    modules=[dict(file=f, line=1, byteOffset=dict(start=0, end=size))
                             for f, size in self._files.items()], definitions=definitions, sites=sites)
