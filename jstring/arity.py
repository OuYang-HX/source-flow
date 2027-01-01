"""Check only the argument contract of a uniquely identified declaration.

An unequal written count does not imply a binding error. In particular,
ordinary JavaScript functions accept both fewer and more positional arguments.
No argument values, types or target bodies are evaluated.
"""
from __future__ import annotations

from tree_sitter import Node

from .direct_calls import _POSITIONAL_LIMIT, _name, _require, _scope, arguments, parameters
from .model import children, text
from .structure import position
from .symbols import _modifiers

_WEB = {"javascript", "typescript", "tsx", "arkts"}
_DYNAMIC = _WEB | {"python"}
# Scope lookup also serves declaration-based facts in the sibling grammars.
# Written arity retains its narrower public contract for script files.
_KINDS = {"python": "function_definition", "javascript": "function_declaration",
          "typescript": "function_declaration", "java": "method_declaration",
          "rust": "function_item", "go": "function_declaration"}
_TARGET_KINDS = {**_KINDS, **dict.fromkeys(_WEB, "function_declaration")}


def _identifier(node, lang):
    _require(node and node.type == "identifier" and node.end_byte - node.start_byte <= 256
             and b"\\" not in node.text, "expected simple identifier")
    return _name(node, lang)


def _ordinary_module(root, node, lang):
    """Exclude decorators, script-level redirections and mutable signature metadata."""
    _require(root.descendant_count <= 4096 and root.end_byte <= 512 * 1024, "module inspection limit exceeded")
    web = lang in _WEB
    if web:
        from .argument_shape import check_item
    pending = children(root)
    for item in pending:
        _require(item.type == _TARGET_KINDS[lang] or item.type == "expression_statement" and children(item) == [node],
                 "expected top-level function declarations")
    while pending:
        item = pending.pop()
        kind = item.type
        if web and kind in {"arguments", "formal_parameters", "number", "variable_declarator"}:
            check_item(item)
        _require(kind not in {"attribute", "member_expression", "subscript", "subscript_expression",
                                   "global_statement", "nonlocal_statement", "with_statement", "import_statement",
                                   "import_from_statement", "decorated_definition", "class_definition",
                                   "class_declaration", "class", "function_expression", "arrow_function", "lambda",
                                   "named_expression", "catch_clause", "except_clause", "match_statement"},
                 "dynamic or nested binding context")
        if kind == _TARGET_KINDS[lang]:
            _require(item.parent == root, "nested function binding")
        if kind == "identifier" and item.end_byte - item.start_byte <= 256:
            _require(_name(item, lang) not in {"eval", "exec"}, "dynamic binding context")
        pending.extend(children(item))


def _target(resolver, file, node, root, unit, lang):
    _require(lang in _TARGET_KINDS, "unsupported target language")
    scope = _scope(node, root, lang)
    _require(scope == unit.node and (scope.type == _TARGET_KINDS[lang] or scope == root and lang in _DYNAMIC),
             "unsupported caller scope")
    _require(not scope.child_by_field_name("type_parameters"), "generic caller binding context")
    if lang == "java":
        # Never let overload selection use the argument count under examination.
        _require(not node.child_by_field_name("object") and "static" in _modifiers(scope),
                 "expected unqualified static call")
        name = node.child_by_field_name("name")
        _identifier(name, lang)
        index = resolver._index(lang)
        owner = index.owner(file, node)
        _require(not isinstance(owner, str) and owner.node.type == "class_declaration",
                 "uncertain declaring class")
        group = index.method_group(owner, None, text(name))
        _require(not isinstance(group, str) and group[0].node == owner.node and len(group[1]) == 1
                 and "static" in _modifiers(group[1][0]), "unresolved or overloaded static method")
    else:
        _identifier(node.child_by_field_name("function"), lang)
        if lang in _DYNAMIC:
            _ordinary_module(root, node, lang)
            if lang in _WEB:
                _require(len(resolver._index(lang).modules) == 1, "uncertain shared script scope")
        elif lang == "go":
            index = resolver._index(lang)
            table = index.tables.get(file)
            _require(table is not None and sum(other is table for other in index.tables.values()) == 1
                     and root.child_count <= 4096
                     and all(n.type in {"package_clause", "function_declaration"} for n in children(root)),
                     "uncertain Go package scope")
    source, target = resolver._lookup(file, node, scope, lang)
    _require(source == file and target.type == _TARGET_KINDS[lang] and target.child_by_field_name("body")
             and not target.child_by_field_name("type_parameters") and target.child_count <= 256
             and not any(n.type == "async" for n in target.children), "unsupported function declaration")
    _require(lang == "java" or target.parent == root, "expected file-level declaration")
    return target


def _python_arguments(node):
    args = node.child_by_field_name("arguments")
    _require(node.type == "call" and args and args.type == "argument_list"
             and args.child_count <= 3 * _POSITIONAL_LIMIT, "expected explicit Python arguments")
    parts = children(args)
    _require(len(parts) <= _POSITIONAL_LIMIT, "argument limit exceeded")
    keywords = set()
    for part in parts:
        if part.type == "keyword_argument":
            key = _identifier(part.child_by_field_name("name"), "python")
            _require(key not in keywords, "duplicate written keyword")
            keywords.add(key)
        else:
            _require(not keywords and part.type not in {"list_splat", "dictionary_splat", "generator_expression"},
                     "uncertain Python argument expansion or order")
    return len(parts), keywords


def _python_formals(params, argc, keywords):
    names, required = {}, set()
    positional_only, positional_limit = 0, None
    default_seen = False
    for part in children(params):
        if part.type == "positional_separator":
            _require(names and not positional_only and positional_limit is None, "invalid positional separator")
            positional_only = len(names)
            continue
        if part.type == "keyword_separator":
            _require(positional_limit is None, "duplicate keyword separator")
            positional_limit = len(names)
            continue
        default = part.type in {"default_parameter", "typed_default_parameter"}
        name = (part.child_by_field_name("name") if default else
                part.named_child(0) if part.type == "typed_parameter" else part)
        key = _identifier(name, "python")
        _require(key not in names and len(names) < _POSITIONAL_LIMIT, "duplicate or excessive Python parameters")
        if positional_limit is None:
            _require(not default_seen or default, "required positional parameter after default")
            default_seen = default
        if not default:
            required.add(key)
        names[key] = len(names)
    _require(positional_limit is None or positional_limit < len(names), "empty keyword-only section")
    limit = len(names) if positional_limit is None else positional_limit
    count = argc - len(keywords)
    issues = {"tooManyPositional"} if count > limit else set()
    filled = {key for key, index in names.items() if index < min(count, limit)}
    for key in keywords:
        if key not in names:
            issues.add("unexpectedKeyword")
        elif names[key] < positional_only:
            issues.add("positionalOnlyKeyword")
        elif key in filled:
            issues.add("duplicateBinding")
        else:
            filled.add(key)
    if required - filled:
        issues.add("missingRequired")
    return len(names), len(required), limit, issues


def _web_formals(params, lang):
    names, minimum, optional = set(), 0, False
    for part in children(params):
        if lang == "javascript":
            name = part.child_by_field_name("left") if part.type == "assignment_pattern" else part
        else:
            _require(part.type in {"required_parameter", "optional_parameter"}, "unsupported TypeScript parameter")
            name = part.child_by_field_name("pattern")
            annotation = part.child_by_field_name("type")
            value = part.child_by_field_name("value")
            if annotation:
                _require(annotation.child_count <= 8, "unsupported type annotation")
                types = children(annotation)
                _require(len(types) == 1 and types[0].type == "predefined_type"
                         and types[0].end_byte - types[0].start_byte <= 8
                         and types[0].text in {b"number", b"boolean", b"string"}, "uncertain required parameter type")
            else:
                _require(value and value.type in {"number", "string", "true", "false"}, "untyped parameter")
            if part.type == "optional_parameter":
                _require(not value, "optional parameter with default")
                optional = True
            elif not value:
                _require(not optional, "required parameter after optional parameter")
                # A default before a later required slot cannot just be omitted.
                minimum = len(names) + 1
        key = _identifier(name, lang)
        _require(key not in names and len(names) < _POSITIONAL_LIMIT, "duplicate or excessive parameters")
        names.add(key)
    return len(names), minimum


def _single_go_argument(arg):
    # A sole nested call may supply several arguments, even through parentheses.
    for _ in range(16):
        if arg.type != "parenthesized_expression":
            _require(arg.type != "call_expression", "possible multiple-return Go argument")
            return
        _require(arg.child_count <= 16 and len(parts := children(arg)) == 1, "uncertain Go argument")
        arg = parts[0]
    raise ValueError("Go argument nesting limit exceeded")


def describe(resolver, file: str, node: Node, unit) -> dict:
    """Resolve independently of arity, then test explicit parameter binding."""
    result = dict(complete=False, contract="unknown", comparison="unknown", issues=[], reasons=[], evidence=[])
    try:
        root = resolver.ev.root_of(file)
        lang = resolver.ev.language_of(file)
        native = lang in {"c", "cpp"}
        _require(root and not root.has_error and (native or lang in _KINDS) and unit.lang == lang
                 and isinstance(node, Node) and node.child_count <= 256
                 and resolver.ev.exact_node(file, *node.byte_range) == node, "unsupported call or snapshot")
        if lang == "python":
            argc, keywords = _python_arguments(node)
        else:
            actual = arguments(node, lang)
            if lang == "go" and len(actual) == 1:
                _single_go_argument(actual[0])
            argc, keywords = len(actual), set()
        if native:
            from .native_arity import declaration
            target, name, formals = declaration(resolver, file, node, root, unit, lang)
        else:
            target = _target(resolver, file, node, root, unit, lang)
            name = target.child_by_field_name("name")
            formals = target.child_by_field_name("parameters")
        _require(formals and formals.child_count <= 3 * _POSITIONAL_LIMIT, "parameter list limit exceeded")
        mode = {"python": "binding", "javascript": "permissive"}.get(lang, "static")
        if lang == "python":
            total, minimum, limit, issues = _python_formals(formals, argc, keywords)
        else:
            if lang in _WEB:
                total, minimum = _web_formals(formals, lang)
            else:
                total = minimum = len(parameters(target, lang))
            limit = None if lang == "javascript" else total
            issues = set()
            if argc < minimum:
                issues.add("missingRequired")
            if limit is not None and argc > limit:
                issues.add("tooManyPositional")
        maximum = None if lang == "javascript" else total
        evidence = [dict(file=file, role=role, **position(site)) for role, site in (
            ("call", node), ("arguments", node.child_by_field_name("arguments")),
            ("declaration", name), ("parameters", formals))]
        result.update(complete=True, mode=mode, parameters=total, arguments=argc, keywords=len(keywords),
                      minArgs=minimum, maxArgs=maximum, maxPositional=limit,
                      comparison="equal" if argc == total else "fewer" if argc < total else "more",
                      contract="incompatible" if issues else "compatible", issues=sorted(issues), evidence=evidence)
    except ValueError as exc:
        result["reasons"] = [str(exc)]
    return result
