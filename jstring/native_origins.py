"""Immutable, straight-line native text. Preserve normal caller and graph budgets."""
from dataclasses import dataclass

from .argument_sources import _at
from .decision_errors import Exhausted
from .direct_calls import _c_function, arguments, parameters
from .model import children
from .native_text_plan import (_binding, _check_file, _const_char, _identifier, _limit,
                               _need, _parts, _pointer, _shape)
from .ticket_returns import _binding as binding_name

LANGS = {"c", "cpp", "rust"}
NOTE = ("ordinary immutable UTF-8 text only, direct same-file functions, "
        "one initialization per local, no preprocessing or hidden conversions")
_LIMIT = "native origin expression limit exceeded"


@dataclass(slots=True)
class _Plan:
    params: tuple
    values: dict
    reads: dict
    expressions: set
    result: object


def _ref(node):
    _need(node.type == "reference_type")
    _, kind = _shape(node, "&", "primitive_type")
    _need(kind.text == b"str")


def _header(fn, lang, *, linked=False):
    seq = _parts(fn)
    prefix = ()
    if linked and seq and ((lang=="rust" and seq[0].type=="visibility_modifier" and seq[0].text==b"pub")
                           or (lang!="rust" and seq[0].type=="storage_class_specifier" and seq[0].text==b"static")):
        prefix = (seq[0].type,)
        seq = seq[1:]

    def fields(*kinds):
        return _shape(fn,*prefix,*kinds)[len(prefix):]

    if lang == "rust":
        returns = len(seq) == 6
        if returns:
            _, name, _, _, ref, body = fields("fn", "identifier", "parameters",
                                              "->", "reference_type", "block")
            _ref(ref)
        else:
            _, name, _, body = fields("fn", "identifier", "parameters", "block")
    else:
        returns = len(seq) == 4
        if returns:
            qualifier, kind, ptr, body = fields("type_qualifier", "primitive_type",
                                                 "pointer_declarator", "compound_statement")
            _const_char(qualifier, kind)
            _, head = _shape(ptr, "*", "function_declarator")
        else:
            kind, head, body = fields("primitive_type", "function_declarator", "compound_statement")
            _need(kind.text == b"void")
        name, _ = _shape(head, "identifier", "parameter_list")
    params = parameters(fn, lang)
    _limit(len(params) <= 8)
    if lang == "rust" and returns:
        # No lifetime annotations here. Elision must have one input lifetime.
        _need(len(params) == 1)
    for slot in params:
        if lang == "rust":
            _, _, ref = _shape(slot.parent, "identifier", ":", "reference_type")
            _ref(ref)
        else:
            _need(slot.parent.type == "pointer_declarator")
            qualifier, kind, ptr = _shape(slot.parent.parent, "type_qualifier", "primitive_type",
                                           "pointer_declarator")
            _const_char(qualifier, kind)
            _need(_pointer(ptr) == slot)
    return name, params, body, returns


def _literal(node, lang):
    _limit(node.end_byte - node.start_byte <= 1024)
    raw = node.text
    _need(raw[:1] == raw[-1:] == b'"' and len(raw) >= 2 and b'"' not in raw[1:-1]
          and not any(x in raw for x in (b"\\", b"\0", b"\r", b"\n")))
    if lang != "rust":
        _need(b"??" not in raw)


def _result(last, rust):
    if not rust:
        _, value, _ = _shape(last, "return", None, ";")
        return value
    if last.type == "expression_statement":
        last, _ = _shape(last, "return_expression", ";")
    if last.type == "return_expression":
        _, last = _shape(last, "return", None)
    return last


def _file_names(query, root, rust):
    # The ordinary helper check may also index this Rust file. Its conditions
    # differ, so never use its table as evidence for native text.
    _need(root is not None)
    key = query.file, root.id, "native-text"
    cached = query.callers._known_scope(key)
    if cached is not None:
        query.spend(1 + root.descendant_count)
        return cached
    _check_file(root, rust)
    query.spend(1 + root.descendant_count)
    names = set()
    for fn in children(root):
        _need(fn.type == ("function_item" if rust else "function_definition"))
        name = fn.child_by_field_name("name") if rust else _c_function(fn)
        _need(name and _identifier(name).text not in names)
        names.add(name.text)
    result = frozenset(names)
    query.callers._remember_scope(key, result)
    return result


def plan(query, unit):
    owner, lang = unit.node, unit.lang
    if query.native_plans is None:
        query.native_plans = {}
        query.native_names = {}
    if owner in query.native_plans:
        return query.native_plans[owner]
    root = owner.parent
    rust = lang == "rust"
    if root not in query.native_names:
        if query.text_links:
            from .native_text_links import names
            query.native_names[root] = names(query.text_links,owner)
        else:
            query.native_names[root] = _file_names(query, root, rust)
    names = query.native_names[root]
    _limit(len(query.signatures) < query.limits.functions and owner.descendant_count <= 4096)
    query.spend(1 + owner.descendant_count)
    name, params, block, returns = _header(owner, lang, linked=bool(query.text_links))
    body = children(block)
    _need(body and name.text in names)
    binding_name(name.text, lang)
    _limit(len(body) <= 33)
    result = _Plan(params, {}, {}, set(), None)
    slots = {}

    def declare(slot):
        key = _identifier(slot).text
        binding_name(key, lang)
        _need(key not in slots and key not in names)
        slots[key] = slot

    def expression(node, depth=0):
        if depth > 32:
            raise Exhausted(_LIMIT)
        result.expressions.add(node)
        if node.type == "string_literal":
            _literal(node, lang)
        elif node.type == "identifier":
            slot = slots.get(_identifier(node).text)
            _need(slot is not None and unit.bindings.declaration(node) == slot)
            result.reads[node] = slot
        elif node.type == "parenthesized_expression":
            _, child, _ = _shape(node, "(", None, ")")
            expression(child, depth + 1)
        else:
            _need(node.type == "call_expression")
            if query.text_links:
                from .native_text_links import invocation
                actuals = invocation(query,unit,node,slots)
            else:
                callee, _ = _shape(node, "identifier", "arguments" if rust else "argument_list")
                _need(_identifier(callee).text in names and callee.text not in slots)
                actuals = arguments(node, lang)
            _limit(len(actuals) <= 8)
            for item in actuals:
                expression(item, depth + 1)

    def observation(stmt):
        _need(stmt.type == "expression_statement")
        call, _ = _shape(stmt, "call_expression", ";")
        if query.text_links:
            from .native_text_links import invocation
            actuals = invocation(query,unit,call,slots,observe=True)
            _need(1<=len(actuals)<=8)
            for arg in actuals:
                expression(arg)
            return
        target, _ = _shape(call, "identifier", "arguments" if rust else "argument_list")
        key = _identifier(target).text
        binding_name(key, lang)
        # Verify the receiver as well. A text-looking operand alone does not
        # establish the passing convention of an unresolved native call.
        _need(key in names and key not in slots and key != name.text)
        target = query.callers.resolver.resolve(query.file, call)
        _need(target.file == query.file and target.unit.parent == root)
        query.spend(1 + target.unit.child_count)
        _, expected, _, _ = _header(target.unit, lang)
        actuals = target.arguments
        _need(expected == target.params and 1 <= len(actuals) == len(expected) <= 8)
        for arg in actuals:
            expression(arg)

    for slot in params:
        declare(slot)
    # In a procedure every statement after the declarations may be a
    # checked text observation. No assignments or other statements may
    # intervene. A returning helper still has just its final return.
    observing = False
    for stmt in body[:-1] if returns else body:
        if not returns and stmt.type == "expression_statement":
            observing = True
            observation(stmt)
            continue
        _need(not observing)
        slot, value = _binding(stmt, rust)
        expression(value)
        declare(slot)
        result.values[slot] = value
    if returns:
        result.result = _result(body[-1], rust)
        expression(result.result)
    else:
        _need(observing)
    query.signatures[owner] = params
    query.native_plans[owner] = result
    return result


def prepare(query, node):
    page = query.native_plan = plan(query, query.unit)
    _need(node in page.expressions)
    query.formals = page.params
    query.locals_pending.update((query.unit.node,slot) for slot in page.values)


def read(query, node, row, frame):
    page = query.native_plan if frame is None else query.native_plans[frame.unit.node]
    slot = page.reads.get(node)
    _need(slot is not None)
    if slot in page.values:
        key = query.unit.node if frame is None else frame.call
        query.locals_pending.discard((key,slot))
        return "read", [(page.values[slot], slot)], frame
    _need(slot in page.params)
    if frame is None:
        return "read", [(slot,None)], None
    index = page.params.index(slot)
    actual = frame.target.arguments[index]
    query.locals_pending.discard((frame.call,actual))
    parent_file = query.file if frame.parent is None else frame.parent.target.file
    row.update(index=index, formal=_at(frame.target.file,slot), argument=_at(parent_file,actual))
    return "return-argument", [(actual,None)], frame.parent
