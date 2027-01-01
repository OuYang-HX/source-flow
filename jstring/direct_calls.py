"""Bounded direct-call lookup in the explicitly supplied source snapshot.

The looser CallIndex is for navigation only. Summary application requires a
unique declaration, plain positional arguments and an understood binding.
"""
from __future__ import annotations

from dataclasses import dataclass
from unicodedata import normalize

from tree_sitter import Node

from .engine import Evaluator
from .languages import analysis_group, canonical
from .model import children, text
from .structure import FUNCTIONS


class Unresolved(ValueError):
    """A stable diagnostic, without input names or source fragments."""


class IndexLimit(Unresolved):
    """A bounded index is unavailable. A retry in the same snapshot cannot repair it."""

    def __init__(self):
        super().__init__("direct call index limit exceeded")


@dataclass(frozen=True, slots=True)
class Target:
    file: str
    unit: Node
    params: tuple[Node, ...]
    arguments: tuple[Node, ...]


_ECMA = {"javascript", "typescript", "tsx", "arkts"}
_C = {"c", "cpp"}
_NATIVE = _C | {"rust", "go"}
_SUPPORTED = _ECMA | _NATIVE | {"java", "python"}
_POSITIONAL_LIMIT = 64
_CACHE_LIMIT = 4096


def _require(condition, reason="unsupported direct call"):
    if not condition:
        raise Unresolved(reason)


def _language(label):
    try:
        lang = canonical(label)
    except ValueError:
        raise Unresolved("unsupported direct call language") from None
    _require(lang in _SUPPORTED, "unsupported direct call language")
    return lang


def _name(node, lang):
    if lang == "java":
        return text(node)
    if lang == "python":
        return normalize("NFKC", node.text.decode())
    if lang == "rust":
        return normalize("NFC", node.text.decode().removeprefix("r#"))
    return node.text.decode()


def _c_function(unit):
    decl = _declarator(unit.child_by_field_name("declarator"))
    if decl and decl.type == "function_declarator":
        return decl.child_by_field_name("declarator")
    return None


def _declarator(node: Node | None) -> Node | None:
    for _ in range(12):
        if node is None or node.type not in {"pointer_declarator", "reference_declarator", "array_declarator"}:
            return node
        node = node.child_by_field_name("declarator") or (node.named_child(0) if node.named_child_count else None)
    raise Unresolved("declarator nesting limit exceeded")


def parameters(unit: Node, lang: str, *, declaration=False) -> tuple[Node, ...]:
    """Return only the identifier nodes in plain positional signatures."""
    lang = _language(lang)
    _require(isinstance(unit, Node) and unit.type in FUNCTIONS and not unit.has_error
             and not unit.child_by_field_name("type_parameters") and
             (unit.child_by_field_name("body") or
              declaration and lang == "java" and unit.type == "method_declaration"),
             "unsupported function signature")
    signature = _declarator(unit.child_by_field_name("declarator")) if lang in _C else unit
    _require(signature is not None and signature.child_count <= 256, "unsupported signature")
    _require(not any(c.type in {"async", "function_modifiers", "*"} for c in unit.children)
             and unit.type not in {"generator_function", "generator_function_declaration"}
             and not unit.child_by_field_name("receiver"), "unsupported function kind")
    single = signature.child_by_field_name("parameter")
    args = signature.child_by_field_name("parameters")
    if single is not None:
        parts = [single]
    else:
        _require(args and args.child_count <= 3 * _POSITIONAL_LIMIT and not any(
            c.type in {"...", "variadic_parameter"} for c in args.children), "unsupported parameter list")
        parts = children(args)
    names = []
    for p in parts:
        if lang == "go":
            _require(p.child_count <= 3 * _POSITIONAL_LIMIT, "parameter limit exceeded")
            identifiers = p.children_by_field_name("name")
            _require(p.type == "parameter_declaration" and identifiers and
                     all(n.text != b"_" for n in identifiers), "unsupported Go parameter")
            names.extend(identifiers)
            continue
        if lang in _C:
            _require(p.type == "parameter_declaration", "unsupported native parameter")
            name = _declarator(p.child_by_field_name("declarator"))
            if name is None and len(parts) == 1 and p.text == b"void":
                continue
        elif lang == "rust":
            name = p.child_by_field_name("pattern") if p.type == "parameter" else None
        elif lang == "java":
            name = p.child_by_field_name("name") if p.type == "formal_parameter" else None
        elif lang == "python" and p.type == "typed_parameter":
            name = p.named_child(0)
        elif lang in _ECMA and p.type == "required_parameter" and not p.child_by_field_name("value"):
            name = p.child_by_field_name("pattern")
        else:
            name = p
        names.append(name)
    _require(len(names) <= _POSITIONAL_LIMIT, "parameter limit exceeded")
    _require(all(n and n.type == "identifier" and n.end_byte - n.start_byte <= 256 and b"\\" not in n.text
                 for n in names), "expected simple named parameters")
    _require(len({_name(n, lang) for n in names}) == len(names), "duplicate parameters")
    return tuple(names)


def arguments(node: Node, lang: str) -> tuple[Node, ...]:
    """Reject calls with deferred, unpacked, named or otherwise variable arity."""
    lang = _language(lang)
    _require(isinstance(node, Node) and node.child_count <= 256, "expected call expression")
    kind = {"java": "method_invocation", "python": "call"}.get(lang, "call_expression")
    args = node.child_by_field_name("arguments")
    fn = node.child_by_field_name("function")
    _require(node.type == kind and not node.has_error and args and args.type in {"argument_list", "arguments"}
             and not any(c.type in {"?.", "optional_chain"} for c in node.children)
             and not (fn and fn.child_by_field_name("optional_chain"))
             and not node.child_by_field_name("type_arguments"), "expected plain call syntax")
    _require(args.child_count <= 3 * _POSITIONAL_LIMIT, "argument limit exceeded")
    parts = children(args)
    _require(len(parts) <= _POSITIONAL_LIMIT, "argument limit exceeded")
    if lang == "rust":
        # Outer attributes are siblings of the arguments they configure.
        # Neither their arity nor the associated expressions are unconditional.
        _require(not any(n.type in {"attribute_item", "inner_attribute_item"} for n in parts),
                 "conditional Rust argument list")
    _require(not any(n.type in {"keyword_argument", "list_splat", "dictionary_splat",
                                "spread_element", "variadic_argument", "pack_expansion",
                                "parameter_pack_expansion", "generator_expression"} for n in parts),
             "expected positional arguments")
    return tuple(parts)


class DirectCalls:
    """Reuse direct targets and declaration checks only within one snapshot."""

    _java_receivers = {"identifier", "field_access", "this"}
    _record_fields = False
    _storage_bindings = None

    def __init__(self, evaluator: Evaluator, *, max_nodes: int = 200_000, unit_for=None):
        _require(type(max_nodes) is int and max_nodes >= 0, "invalid direct call budget")
        self.ev = evaluator
        self._unit_for = unit_for
        self._max_nodes = max_nodes
        self._groups = {}
        self._locations = {}
        self._results: dict[tuple[str, Node], Target | str] = {}
        self._signatures: dict[Node, tuple[Node, ...] | str] = {}
        self._locals: dict[Node, set[str] | None] = {}

    def _index(self, lang):
        group = analysis_group(lang)
        if group not in self._groups:
            # Bound a cold pass, including punctuation. Other language families
            # do not consume this budget. Do not retry a partial index.
            self._groups[group] = None
            if lang == "java" and self.ev.java_index == "declarations":
                # Use all names in the snapshot, never just the files containing
                # queries. Unrelated method bodies do not compete for this quota.
                index = self.ev.java_symbols
                if index.declaration_cost > self._max_nodes:
                    raise IndexLimit()
                self._groups[group] = index
                self._locations = index.locations
                return index
            langs = {file: language for file in self.ev.files()
                     if (language := self.ev.language_of(file)) and analysis_group(language) == group}
            if len(langs) > 4096:
                raise IndexLimit()
            roots = {file: root for file in langs if (root := self.ev.root_of(file)) is not None}
            if sum(r.descendant_count for r in roots.values()) > self._max_nodes:
                raise IndexLimit()
            if lang == "java":
                self._locations = {root: file for file, root in roots.items()}
                index = self.ev.java_symbols
            elif lang == "python":
                from .python_links import Links
                index = Links(roots, langs)
            elif lang in _ECMA:
                index = _modules(roots, langs)
            elif lang in _NATIVE:
                index = _Native(roots, langs, lang, records=self._record_fields)
            else:
                raise Unresolved("unsupported direct call language")
            self._groups[group] = index
        index = self._groups[group]
        if index is None:
            raise IndexLimit()
        return index

    def _local_names(self, unit, lang):
        if unit not in self._locals:
            from .bindings import Bindings
            try:
                if self._storage_bindings and lang in _C:
                    info = self._storage_bindings(unit, lang, max_nodes=4096)
                else:
                    info = self._unit_for(unit, lang).bindings if self._unit_for else Bindings(unit, lang)
            except ValueError:
                raise Unresolved("direct call binding limit exceeded") from None
            # Only a direct-name lookup needs this refinement. Keep catch
            # variables out of the ordinary lexical/IR storage model.
            if (lang in _ECMA | {"cpp"} and not self._storage_bindings
                    and info.issues-{"possible alias"}=={"unsupported binding construct: catch_clause"}):
                from .call_bindings import CallBindings
                info = CallBindings(unit,lang,max_nodes=4096)
            # Address-taking alone does not introduce another callee name.
            self._locals[unit] = None if info.issues - {"possible alias"} else {
                normalize("NFC", name) if lang == "rust" else name for _, name, _, _ in info.locals_in_order()
            }
        _require(self._locals[unit] is not None, "uncertain local bindings")
        return self._locals[unit]

    def _lookup(self, file, node, scope, lang):
        fn = node.child_by_field_name("function")
        if lang == "java":
            name = node.child_by_field_name("name")
            _require(name and name.type == "identifier" and name.end_byte - name.start_byte <= 256,
                     "expected a Java method name")
            receiver = node.child_by_field_name("object")
            if receiver is not None:
                _require(receiver.type in self._java_receivers and
                         receiver.end_byte - receiver.start_byte <= 512, "unsupported Java receiver")
            index = self._index(lang)
            owner = index.owner(file, node)
            if isinstance(owner, str):
                raise Unresolved(owner)
            method = self._java_method(file, node, index, owner, receiver, text(name))
            if isinstance(method, str):
                raise Unresolved(method)
            return self._locations[method.parent.parent.parent], method

        _require(fn is not None and fn.end_byte - fn.start_byte <= 512, "expected a direct callee")
        if lang == "python":
            _require(fn.type in {"identifier", "attribute"}, "expected a direct callee")
            block = scope if scope.type == "module" else scope.child_by_field_name("body")
            result = self._index(lang).lookup(file, block, fn, {})
            _require(result and result[1].type == "function_definition", "unresolved Python function")
            return result

        receiver = fn.child_by_field_name("object") if fn.type == "member_expression" else fn
        _require(receiver and receiver.type == "identifier", "expected a direct callee")
        index = self._index(lang)
        if scope.type in FUNCTIONS:
            name = _name(receiver, lang)
            _require(not (lang in _ECMA and name == "arguments") and name not in self._local_names(scope, lang),
                     "shadowed callee")
        if lang in _ECMA:
            return _ecma_lookup(index, file, fn, scope)
        return index.lookup(file, fn)

    def _java_method(self, file, node, index, owner, receiver, name):
        return index.direct_method(owner, text(receiver) if receiver else None, name)

    def _signature(self, source, unit):
        formal = self._signatures.get(unit)
        if formal is None:
            lang = self.ev.language_of(source)
            try:
                formal = parameters(unit, lang)
                if lang == "python":
                    _require(not _contains_yield(unit), "generator function")
            except Unresolved as exc:
                formal = str(exc)
            if len(self._signatures) < _CACHE_LIMIT:
                self._signatures[unit] = formal
        if isinstance(formal, str):
            raise Unresolved(formal)
        return formal

    def resolve(self, file: str, node: Node) -> Target:
        _require(isinstance(node, Node), "expected call expression")
        key = (file, node)
        cached = self._results.get(key)
        if isinstance(cached, str):
            raise Unresolved(cached)
        if cached is not None:
            return cached
        root = self.ev.root_of(file)
        _require(root is not None and self.ev.exact_node(file, *node.byte_range) == node,
                 "call is outside this snapshot")
        try:
            lang = self.ev.language_of(file)
            actual = arguments(node, lang)
            scope = _scope(node, root, lang)
            source, unit = self._lookup(file, node, scope, lang)
            formal = self._signature(source, unit)
            _require(len(actual) == len(formal), "argument count mismatch")
            result = Target(source, unit, formal, actual)
        except IndexLimit:
            # The negative group entry keeps the typed reason on repeated queries.
            raise
        except Unresolved as exc:
            if len(self._results) < _CACHE_LIMIT:
                self._results[key] = str(exc)
            raise
        if len(self._results) < _CACHE_LIMIT:
            self._results[key] = result
        return result


def _scope(node, root, lang):
    context = None
    local_block = False
    for _ in range(128):
        if node == root:
            if lang in _NATIVE:
                _require(context and context.parent == root, "expected file-level function")
                if lang in _C:
                    caller = _c_function(context)
                    _require(caller and caller.type == "identifier", "expected unqualified caller")
            _require(context is not None or not local_block, "unsupported block-local binding")
            return context or root
        parent = node.parent
        _require(parent is not None, "missing enclosing scope")
        if parent.type in FUNCTIONS:
            _require(context is None and node == parent.child_by_field_name("body"),
                     "nested or deferred binding")
            context = parent
        if lang == "java":
            _require(parent.type != "explicit_constructor_invocation", "constructor delegation")
        elif lang == "python":
            _require(parent.type not in {"lambda", "list_comprehension", "set_comprehension",
                                         "dictionary_comprehension", "generator_expression"}
                     and (context is not None or parent.type != "class_definition"),
                     "unsupported Python binding scope")
        elif lang in _ECMA:
            _require(parent.type not in {"with_statement", "internal_module", "class_static_block", "class"}
                     and not (parent.type == "function_expression" and parent.child_by_field_name("name")),
                     "dynamic or nested scope")
            if parent.type in {"statement_block", "for_statement", "for_in_statement", "catch_clause", "switch_body"}:
                _require(context is None, "block-local function")
                local_block = True
        node = parent
    raise Unresolved("call nesting limit exceeded")


def _contains_yield(unit):
    stack = [unit.child_by_field_name("body")]
    while stack:
        node = stack.pop()
        if node.type == "yield":
            return True
        if node.type not in FUNCTIONS:
            stack.extend(node.named_children)
    return False


def _modules(roots, langs):
    from .ecma import _identifiers, _value, _write_names
    from .ecma_links import Modules, Reference

    class CallableModules(Modules):
        def _statement(self, file, mod, stmt, touched):
            super()._statement(file, mod, stmt, touched)
            if stmt.type == "import_statement":
                for key in _identifiers(stmt) & touched & mod.imports:
                    mod.scope[key] = self._definition(file, mod, None)
                return
            # The constant adapter models direct bindings. A block-scoped
            # declaration or a destructuring var can also replace a function.
            decl = stmt.child_by_field_name("declaration") or stmt
            if decl.type not in {"variable_declaration", "lexical_declaration", "ambient_declaration",
                                 "statement_block", "switch_statement", "try_statement", "labeled_statement",
                                 "with_statement", "for_statement", "for_in_statement", "while_statement",
                                 "do_statement", "if_statement"}:
                return
            pending = [decl]
            while pending:
                part = pending.pop()
                if part.type == "variable_declarator":
                    name = part.child_by_field_name("name")
                    if part.parent != decl or not name or name.type != "identifier" or name.text.decode() in touched:
                        for key in _write_names(part):
                            mod.scope[key] = self._definition(file, mod, None)
                elif part.type in FUNCTIONS or part.type == "function_signature":
                    if name := part.child_by_field_name("name"):
                        mod.scope[name.text.decode()] = self._definition(file, mod, None)
                elif part.type != "expression_statement":
                    pending.extend(part.named_children)

        def _definition(self, file, mod, node):
            # Keep the export/import and reassignment checks. A direct target
            # may have a statement body, so do not apply the string-only test.
            if node is not None and node.type in {"function_declaration", "function_expression", "arrow_function"}:
                return Reference(self, file, node=node)
            return super()._definition(file, mod, node)

    return CallableModules(roots, langs, _value, _write_names)


def _ecma_lookup(index, file, fn, scope):
    from .ecma_links import Reference

    mapping = index.modules[file].scope
    if fn.type == "member_expression":
        prop = fn.child_by_field_name("property")
        _require(prop and prop.type == "property_identifier" and not fn.child_by_field_name("optional_chain"),
                 "unsupported module member")
        namespace = mapping.get(fn.child_by_field_name("object").text.decode())
        _require(isinstance(namespace, Reference), "unknown module namespace")
        ref = namespace.member(prop.text.decode())
    else:
        ref = mapping.get(fn.text.decode())
    for _ in range(16):
        _require(isinstance(ref, Reference) and ref.file in index.modules, "unresolved module function")
        if ref.node is not None:
            unit = ref.node
            _require(unit.type in {"function_declaration", "function_expression", "arrow_function"}
                     and not (unit.type == "function_expression" and unit.child_by_field_name("name")),
                     "unsupported module function")
            if scope.type == "program" and file == ref.file and unit.type != "function_declaration":
                _require(unit.end_byte <= fn.start_byte, "uninitialized module function")
            return ref.file, unit
        _require(ref.export is not None, "expected a function export")
        mod = index.modules[ref.file]
        binding = mod.exports.get(ref.export)
        ref = mod.scope.get(binding) if isinstance(binding, str) else binding
    raise Unresolved("module binding limit exceeded")


class _Native:
    """Only unqualified functions at file scope, or in one supplied Go package."""

    def __init__(self, roots, langs, lang, *, records=False):
        from .go_scope import directory as go_directory, package_of
        from .native_links import _c_unit

        self.lang = lang
        self.tables = {}
        self.imports = {}
        packages = {}
        bad_dirs = {go_directory(f) for f in langs if f not in roots} if lang == "go" else set()
        for file, root in roots.items():
            nodes = children(root)
            if lang == "go":
                directory = go_directory(file)
                package = package_of(nodes)
                if directory in bad_dirs or not package:
                    bad_dirs.add(directory)
                    continue
                key = (directory, package)
                table = packages.setdefault(key, {})
                # Dot imports can introduce unqualified functions.
                self.imports[file] = _go_imports(nodes)
                if b"." not in self.imports[file]:
                    self.tables[file] = table
            else:
                table = {}
                self.tables[file] = table
                # Never guess the effects of preprocessing, imported overloads
                # or conditional Rust declarations.
                if records and lang == "rust":
                    from .native_records import copy_marker
                    nodes = [n for n in nodes if not copy_marker(n)]
                if lang in _C and _c_unit(nodes)[0] is None:
                    continue
                if any(n.type not in {"function_item", "function_definition", "struct_item",
                                     "struct_specifier", "type_definition", "enum_item", "enum_specifier"}
                       for n in nodes):
                    continue
            for n in nodes:
                if lang == "go" and n.type in {"type_declaration", "const_declaration", "var_declaration"}:
                    declarations = children(n)
                    while declarations:
                        spec = declarations.pop()
                        if spec.type == "var_spec_list":
                            declarations.extend(children(spec))
                            continue
                        for ident in spec.children_by_field_name("name"):
                            if ident.is_named and not ident.is_extra:
                                table[_name(ident, lang)] = None
                if n.type not in {"function_declaration", "function_item", "function_definition"}:
                    continue
                ident = _c_function(n) if lang in _C else n.child_by_field_name("name")
                if ident and ident.type == "identifier":
                    key = _name(ident, lang)
                    if lang == "go" and key in {"_", "init"}:
                        # Neither a blank declaration nor a package initializer
                        # introduces an ordinary package-level callable name.
                        continue
                    table[key] = None if key in table else (file, n)
        if bad_dirs:
            self.tables = {f: table for f, table in self.tables.items() if go_directory(f) not in bad_dirs}

    def absent_go_name(self, file, fn):
        """A missing package entry differs from an ambiguous or invalid one."""
        return (self.lang == "go" and fn.type == "identifier" and file in self.tables
                and fn.text not in self.imports.get(file, ())
                and _name(fn, self.lang) not in self.tables[file])

    def lookup(self, file, fn):
        _require(fn.type == "identifier" and fn.text not in self.imports.get(file, ()),
                 "expected an unqualified function")
        result = self.tables.get(file, {}).get(_name(fn, self.lang))
        _require(result, "unresolved native function")
        if self.lang in _C:
            _require(result[1].start_byte < fn.start_byte, "missing preceding declaration")
        return result


def _go_imports(nodes):
    names = set()
    pending = [node for node in nodes if node.type == "import_declaration"]
    while pending:
        item = pending.pop()
        if item.type == "import_spec":
            if alias := item.child_by_field_name("name"):
                names.add(alias.text)
        else:
            pending.extend(item.named_children)
    return names
