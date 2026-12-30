"""Bind an ordinary Python call to its source declaration, without evaluating it."""
from __future__ import annotations

from typing import NamedTuple

from tree_sitter import Node

from .arity import _identifier
from .direct_calls import Unresolved, _POSITIONAL_LIMIT, _name, _require, _scope
from .model import children
from .structure import position


class _Formal(NamedTuple):
    name: str
    site: Node
    kind: str
    default: Node | None


class _Actual(NamedTuple):
    written: int | None
    kind: str
    value: Node
    key: Node | None = None
    name: str | None = None


def _one(node):
    parts = children(node)
    _require(len(parts) == 1, "expected one argument expression")
    return parts[0]


def _literal(node, kind):
    for _ in range(16):
        if node.type != "parenthesized_expression":
            _require(node.type == kind, "expected a fixed literal expansion")
            return node
        node = _one(node)
    raise ValueError("argument nesting limit exceeded")


def _module_check(resolver, root, check):
    # One immutable root can contain many distinct calls. Share only source
    # checks and stable diagnostics. Do not retain exceptions or call answers.
    checked = getattr(resolver, "_call_binding_modules", None)
    if checked is None:
        checked = resolver._call_binding_modules = {}
    if root not in checked:
        if len(checked) >= 128:
            del checked[next(iter(checked))]
        checked[root] = {}
    entry = checked[root]
    if check not in entry:
        try:
            entry[check] = check(root)
        except Unresolved as exc:
            entry[check] = str(exc)
    result = entry[check]
    if isinstance(result, str):
        raise Unresolved(result)
    return result


def _module(root):
    pending = [root]
    while pending:
        current = pending.pop()
        if current.type == "identifier":
            _require(current.end_byte - current.start_byte <= 256, "identifier limit exceeded")
            _require(_name(current, "python") not in {
                "__defaults__", "__kwdefaults__", "__code__", "__dict__", "exec", "eval"
            }, "possible dynamic signature or scope")
        pending.extend(children(current))


def _plain_header(function):
    """Defaults and annotations run while the surrounding namespace is built."""
    body = function.child_by_field_name("body")
    pending = [n for n in children(function) if n != body]
    while pending:
        part = pending.pop()
        if part.type == "string":
            _string_key(part)
            continue
        _require(part.type in {"identifier", "parameters", "type", "typed_parameter", "default_parameter",
                               "typed_default_parameter", "positional_separator", "keyword_separator",
                               "dictionary_splat_pattern", "list_splat_pattern", "integer", "float",
                               "true", "false", "none", "ellipsis"}, "dynamic function header")
        pending.extend(children(part))


def _declarations(root):
    declarations, statements = {}, []
    for item in children(root):
        original = item.child_by_field_name("definition") if item.type == "decorated_definition" else item
        if original.type not in {"function_definition", "class_definition"}:
            statements.append(item)
            continue
        if original.type == "function_definition":
            _plain_header(original)
        key = _identifier(original.child_by_field_name("name"), "python")
        _require(key not in declarations, "ambiguous module declaration")
        declarations[key] = item
    return declarations, statements


def _closed_region(resolver, file, root, scope, node):
    """A direct statement with no intervening invocation or reassignment.

    The normal resolver deliberately refuses descriptors and decorated names.
    For these two cases admit only unique declarations, optionally one fresh
    local construction, and the selected statement. Never search by arity.
    """
    _require(root.named_child_count <= 128, "declaration region limit exceeded")
    links = resolver._index("python")
    _require(file not in links._disabled, "dynamic Python namespace")
    declarations, statements = _module_check(resolver, root, _declarations)
    if scope != root:
        _require(not statements and scope.type == "function_definition",
                 "open caller environment")
        body = scope.child_by_field_name("body")
        # A named expression inside an argument can make the callee or the
        # constructor local before that argument has even been evaluated.
        _formals(scope.child_by_field_name("parameters"))
        _require(links._table(file, body).keys().isdisjoint(declarations), "shadowed module declaration")
        statements = children(body)
    allowed = {"expression_statement"} if scope == root else {"return_statement", "expression_statement"}
    _require(len(statements) in {1, 2} and statements[-1].type in allowed
             and _one(statements[-1]) == node, "expected a direct call statement")
    _require(all(d == scope or d.end_byte <= statements[0].start_byte for d in declarations.values()),
             "uncertain declaration order")
    return declarations, statements[:-1], links


def _identity(resolver, file, root, scope, node, name):
    declarations, setup, links = _closed_region(resolver, file, root, scope, node)
    decorated = declarations.get(name)
    _require(not setup and decorated and decorated.type == "decorated_definition"
             and all(d == decorated or d.type == "function_definition" for d in declarations.values()),
             "expected an isolated decorated declaration")
    target = decorated.child_by_field_name("definition")
    _require(target.type == "function_definition", "expected a decorated function")
    decorators = [d for d in children(decorated) if d.type == "decorator"]
    _require(1 <= len(decorators) <= 8, "decorator limit exceeded")
    proof = []
    for site in decorators:
        token = _one(site)
        _identifier(token, "python")
        lookup = links.lookup(file, root, token, {})
        _require(lookup and lookup[0] == file, "unresolved decorator")
        helper = lookup[1]
        _require(helper.type == "function_definition" and helper.parent == root
                 and not helper.child_by_field_name("type_parameters")
                 and not any(c.type == "async" for c in helper.children), "indirect decorator")
        formals = _formals(helper.child_by_field_name("parameters"))
        _require(len(formals) == 1 and formals[0].kind in {"positional-only", "positional-or-keyword"}
                 and formals[0].default is None, "uncertain decorator signature")
        body = children(helper.child_by_field_name("body"))
        if len(body) == 2 and body[0].type == "expression_statement":
            _string_key(_one(body[0]))  # Only an inert unescaped docstring.
            body = body[1:]
        _require(len(body) == 1 and body[0].type == "return_statement"
                 and _identifier(_one(body[0]), "python") == formals[0].name,
                 "decorator may replace or modify its argument")
        proof.extend((("decorator", token), ("identity-return", body[0])))
    return target, None, "identity-decorated", proof


def _fresh(site):
    _require(site.type == "call" and site.child_by_field_name("arguments").type == "argument_list"
             and not children(site.child_by_field_name("arguments")), "expected an empty construction")
    return _identifier(site.child_by_field_name("function"), "python")


def _method(resolver, file, root, scope, node, fn):
    declarations, setup, _ = _closed_region(resolver, file, root, scope, node)
    _require(all(d.type in {"function_definition", "class_definition"} for d in declarations.values()),
             "dynamic class environment")
    base = fn.child_by_field_name("object")
    name = _identifier(fn.child_by_field_name("attribute"), "python")
    receiver = creation = None
    if setup:
        _require(setup[0].type == "expression_statement", "expected a construction statement")
        assignment = _one(setup[0])
        _require(assignment.type == "assignment" and not assignment.child_by_field_name("type")
                 and assignment.child_by_field_name("right"), "expected one fresh assignment")
        local = _identifier(assignment.child_by_field_name("left"), "python")
        _require(local not in declarations, "construction shadows a declaration")
        creation = assignment.child_by_field_name("right")
        key = _fresh(creation)
        ref = _identifier(base, "python")
        _require(ref in {local, key}, "unresolved receiver")
        if ref == local:
            receiver = base
    elif base.type == "call":
        receiver = creation = base
        key = _fresh(base)
    else:
        key = _identifier(base, "python")
    owner = declarations.get(key)
    _require(owner and owner.type == "class_definition" and not owner.child_by_field_name("superclasses")
             and not owner.child_by_field_name("type_parameters")
             and all(d == owner or d.type == "function_definition" for d in declarations.values()),
             "expected a plain local class")
    methods = {}
    for part in children(owner.child_by_field_name("body")):
        _require(part.type == "function_definition", "custom class body or method descriptor")
        _plain_header(part)
        method = _identifier(part.child_by_field_name("name"), "python")
        _require(not method.startswith("__") and method not in methods,
                 "custom construction, lookup or duplicate method")
        methods[method] = part
    _require(name in methods, "unknown method")
    proof = [("class", owner.child_by_field_name("name"))]
    if receiver:
        proof.extend((("construction", creation), ("receiver", receiver)))
    return methods[name], receiver, "instance-method" if receiver else "class-access", proof


def _declaration(resolver, file, node, unit):
    ev = resolver.ev
    _require(isinstance(node, Node) and node.type == "call" and unit.lang == "python"
             and ev.language_of(file) == "python" and ev.exact_node(file, *node.byte_range) == node,
             "expected a Python call in this snapshot")
    root = ev.root_of(file)
    _require(root and not root.has_error, "incomplete Python syntax")
    _require(root.descendant_count <= 8192 and root.end_byte <= 512 * 1024,
             "Python module limit exceeded")
    _module_check(resolver, root, _module)
    fn = node.child_by_field_name("function")
    scope = _scope(node, root, "python")
    _require(scope == unit.node and (scope == root or scope.parent == root),
             "expected an ordinary caller scope")
    if scope == root:
        # _scope has already bounded this ancestor chain.
        parent = node.parent
        while parent != root:
            _require(parent.type not in {"return_statement", "yield", "await"},
                     "function-only expression at module scope")
            parent = parent.parent
    if fn.type == "attribute":
        return _method(resolver, file, root, scope, node, fn)
    name = _identifier(fn, "python")
    try:
        source, target = resolver._lookup(file, node, scope, "python")
    except Unresolved:
        return _identity(resolver, file, root, scope, node, name)
    _require(source == file and target.parent == root and target.type == "function_definition",
             "expected a direct module function declaration")
    return target, None, None, []


def _formals(node):
    parts = children(node)
    _require(len(parts) <= _POSITIONAL_LIMIT + 2, "parameter limit exceeded")
    params, names = [], set()
    slash = star = default_seen = False
    bare_star = False
    for i, item in enumerate(parts):
        if item.type == "positional_separator":
            _require(params and not slash and not star, "invalid positional separator")
            slash = True
            params = [p._replace(kind="positional-only") for p in params]
            continue
        if item.type == "keyword_separator":
            _require(not star, "invalid keyword separator")
            bare_star = star = True
            continue
        default = item.child_by_field_name("value")
        head = item.child_by_field_name("name") or (
            item.named_child(0) if item.type == "typed_parameter" else item)
        _require(head is not None, "missing parameter")
        if head.type == "list_splat_pattern":
            _require(not star and not default, "invalid positional collector")
            star = True
            kind, site = "var-positional", _one(head)
        elif head.type == "dictionary_splat_pattern":
            _require(i == len(parts) - 1 and not default, "invalid keyword collector")
            kind, site = "var-keyword", _one(head)
        else:
            site = head
            if star:
                kind = "keyword-only"
                bare_star = False
            else:
                _require(not default_seen or default, "required parameter follows a default")
                default_seen = default is not None
                kind = "positional-or-keyword"
        name = _identifier(site, "python")
        _require(name not in names and len(params) < _POSITIONAL_LIMIT,
                 "duplicate or excessive Python parameters")
        names.add(name)
        params.append(_Formal(name, site, kind, default))
    _require(not bare_star, "empty keyword-only section")
    return params


def _string_key(node):
    node = _literal(node, "string")
    _require(node.end_byte - node.start_byte <= 258, "mapping key limit exceeded")
    spelling = node.text
    _require(spelling[:1] in (b"'", b'"') and spelling[-1:] == spelling[:1]
             and not spelling.startswith(spelling[:1] * 3) and b"\\" not in spelling,
             "expected an unescaped string key")
    # Keywords in the source are identifiers. Mapping keys are string values
    # and must not undergo the identifier's NFKC normalization.
    return spelling[1:-1].decode()


def _actuals(node):
    _require(node and node.type == "argument_list", "expected an explicit argument list")
    parts = children(node)
    _require(len(parts) <= _POSITIONAL_LIMIT, "written argument limit exceeded")
    positions, keywords = [], []
    written_names = set()
    mapping_seen = repeated = False
    used = replaced = 0
    for i, part in enumerate(parts):
        if part.type == "list_splat":
            _require(not mapping_seen, "iterable unpacking after mapping unpacking")
            values = children(_literal(_one(part), "tuple"))
            used += len(values)
            _require(used <= _POSITIONAL_LIMIT, "expanded argument limit exceeded")
            for value in values:
                _require(value.type not in {"list_splat", "dictionary_splat"}, "nested argument expansion")
                positions.append(_Actual(i, "tuple", value))
        elif part.type == "dictionary_splat":
            mapping_seen = True
            pairs = children(_literal(_one(part), "dictionary"))
            used += len(pairs)
            _require(used <= _POSITIONAL_LIMIT, "expanded argument limit exceeded")
            mapping = {}
            for pair in pairs:
                _require(pair.type == "pair", "nested mapping expansion")
                key = pair.child_by_field_name("key")
                name = _string_key(key)
                # Replacing a key preserves its original insertion index.
                mapping[name] = _Actual(i, "dictionary", pair.child_by_field_name("value"), key, name)
            replaced += len(pairs) - len(mapping)
            keywords.extend(mapping.values())
        elif part.type == "keyword_argument":
            key = part.child_by_field_name("name")
            name = _identifier(key, "python")
            repeated |= name in written_names
            written_names.add(name)
            keywords.append(_Actual(i, "keyword", part.child_by_field_name("value"), key, name))
            used += 1
        else:
            _require(not written_names and not mapping_seen and part.type != "generator_expression",
                     "uncertain positional argument order")
            positions.append(_Actual(i, "positional", part))
            used += 1
        _require(used <= _POSITIONAL_LIMIT, "expanded argument limit exceeded")
    if repeated:
        stage = "syntax"
    elif len({a.name for a in keywords}) < len(keywords):
        stage = "expansion"
    else:
        stage = "binding"
    return len(parts), len(positions), positions + keywords, replaced, stage


def _bind(file, params, actuals, stage):
    eligible = {p.name: i for i, p in enumerate(params)
                if p.kind in {"positional-or-keyword", "keyword-only"}}
    positional_only = {p.name for p in params if p.kind == "positional-only"}
    limit = sum(p.kind in {"positional-only", "positional-or-keyword"} for p in params)
    collectors = {p.kind: i for i, p in enumerate(params) if p.kind.startswith("var-")}
    slots = [[] for _ in params]
    failures = set()
    inputs = []
    if stage != "binding":
        failures.add("duplicateKeyword")
    for i, a in enumerate(actuals):
        index = issue = None
        if stage == "binding":
            if a.name is None:
                index = i if i < limit else collectors.get("var-positional")
                if index is None:
                    issue = "tooManyPositional"
            else:
                index = eligible.get(a.name, collectors.get("var-keyword"))
                if index is None:
                    issue = "positionalOnlyKeyword" if a.name in positional_only else "unexpectedKeyword"
            if index is not None:
                if slots[index] and not params[index].kind.startswith("var-"):
                    issue = "duplicateBinding"
                slots[index].append(i)
            if issue:
                failures.add(issue)
        inputs.append(dict(file=file, index=i, writtenIndex=a.written, kind=a.kind, parameter=index,
                           issue=issue, key=position(a.key) if a.key else None, **position(a.value)))
    outputs = []
    for i, (p, sources) in enumerate(zip(params, slots, strict=True)):
        collector = p.kind.startswith("var-")
        if stage != "binding":
            state = "unbound"
        elif collector:
            state = "collected" if sources else "empty"
        elif sources:
            state = "bound" if len(sources) == 1 else "duplicate"
        elif p.default is not None:
            state = "default"
        else:
            state = "missing"
            failures.add("missingRequired")
        outputs.append(dict(file=file, index=i, kind=p.kind, binding=state, arguments=sources,
                            required=not collector and p.default is None, **position(p.site)))
    return outputs, inputs, sorted(failures)


def describe(resolver, file, node, unit):
    """Project the call's shape, conditional on reaching the written declaration."""
    result = dict(kind="python-call-binding", complete=False, contract="unknown", stage="unknown",
                  reasons=[], assumptions=[], issues=[], parameters=[], arguments=[], evidence=[])
    try:
        target, receiver, kind, proof = _declaration(resolver, file, node, unit)
        _require(not target.child_by_field_name("type_parameters")
                 and not any(c.type == "async" for c in target.children), "unsupported function declaration")
        params = _formals(target.child_by_field_name("parameters"))
        if kind in {"class-access", "instance-method"}:
            # A private formal is mangled inside the class, while keywords in
            # an external call are not. Do not compare their source spellings.
            _require(not any(p.name.startswith("__") and not p.name.endswith("__") for p in params),
                     "class-private parameter spelling")
        written, positional, actuals, replaced, stage = _actuals(node.child_by_field_name("arguments"))
        keywords = len(actuals) - positional
        if receiver:
            _require(len(actuals) < _POSITIONAL_LIMIT, "implicit argument limit exceeded")
            actuals.insert(0, _Actual(None, "receiver", receiver))
        outputs, inputs, issues = _bind(file, params, actuals, stage)
        evidence = [dict(file=file, role=role, **position(site)) for role, site in (
            ("call", node), ("declaration", target.child_by_field_name("name")), *proof)]
        result.update(complete=True, stage=stage, issues=issues, evidence=evidence,
                      contract="incompatible" if issues else "compatible",
                      written=written, positional=positional, keywords=keywords,
                      replaced=replaced, parameters=outputs, arguments=inputs,
                      assumptions=["ordinary Python resolution and unchanged declared signature",
                                   "argument expressions complete normally before binding"]
                      if stage != "syntax" else ["Python 3 call syntax"])
        if kind:
            result.update(targetKind=kind, implicit=int(receiver is not None))
            if kind != "identity-decorated":
                result["assumptions"].append("ordinary class creation and descriptor lookup without mutation")
    except ValueError as exc:
        result["reasons"] = [str(exc)]
    return result
