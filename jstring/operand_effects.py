"""Direct helper writes on ordinary, reference-like local containers.

Summaries have formal positions only. Substitute actual receivers before
applying stores so repeated arguments and local aliases share a write order.
"""
from dataclasses import dataclass

from .argument_sources import _CALL, _at
from .decision_errors import Exhausted
from .handle_syntax import call
from .model import children
from .operand_cells import _ACCESS, _need, _number
from .predicates import parts
from .scalar import _JS

LANGUAGES = _JS | {"java", "python", "go"}


@dataclass(frozen=True, slots=True)
class _Write:
    receiver: int
    value: int
    target: object
    steps: tuple
    source: object


def _one(node):
    items = children(node)
    _need(len(items) == 1, "expected one writer statement")
    return items[0]


def _slot(params, node):
    _need(node.type == "identifier" and node.end_byte-node.start_byte <= 128
          and node.text in params, "expected a direct writer parameter")
    return params[node.text]


def _body(proc, lang, *, linked=False):
    if proc.descendant_count > 1024 or proc.end_byte - proc.start_byte > 65536:
        raise Exhausted("writer size limit exceeded")
    _need(not proc.has_error and not any(t.type in ("async", "*", "decorator", "type_parameters")
                                        for t in proc.children))
    if lang == "java":
        from .symbols import _modifiers
        _need(proc.type == "method_declaration" and proc.child_by_field_name("type").type == "void_type"
              and "static" in _modifiers(proc) and not _modifiers(proc).intersection({"native", "synchronized"}),
              "expected a direct static procedure")
    else:
        top = proc.parent.type in ("module","program","source_file")
        exported = (linked and lang in _JS and proc.parent.type=="export_statement"
                    and proc.parent.parent.type=="program" and children(proc.parent)==[proc])
        _need((top or exported) and proc.type in ("function_definition", "function_declaration")
              and not proc.child_by_field_name("result"), "expected a top-level writer")
    body = proc.child_by_field_name("body")
    _need(body and body.type in ("block", "statement_block"))
    stmts = children(body)
    if lang == "go" and len(stmts) == 1 and stmts[0].type == "statement_list":
        stmts = children(stmts[0])
    _need(stmts, "empty writer")
    if len(stmts) > 32:
        raise Exhausted("writer statement limit exceeded")
    return stmts


def _summary(q, target, lang, active):
    proc = target.unit
    _need(proc not in active, "recursive component writer")
    if len(active) >= 6:
        raise Exhausted("writer call depth exceeded")
    if proc in q.writers:
        entries = q.writers[proc]
        if len(active) + max(len(item.steps) for item in entries) > 6:
            raise Exhausted("writer call depth exceeded")
        return entries
    params = {p.text: i for i, p in enumerate(target.params)}
    _need(1 <= len(params) == len(target.params) <= 8, "invalid writer signature")
    stores = []
    for statement in _body(proc, lang):
        q.spend()
        node = _one(statement) if statement.type == "expression_statement" else statement
        if (lang == "java" and q.storage == "fields" and node.type == "method_invocation"
                and node.child_by_field_name("object")):
            from .direct_calls import arguments
            receiver = node.child_by_field_name("object")
            args = arguments(node, lang)
            _need(len(args) == 1 and node.named_child_count == 3, "expected a direct setter")
            dest, src = _slot(params, receiver), _slot(params, args[0])
            _need(dest != src)
            stores.append(_Write(dest, src, node, ((proc, None),), args[0]))
        elif node.type in _CALL:
            nested, mapping = _resolve(q, node, lang)
            slots = [_slot(params, n) for n in mapping]
            for item in _summary(q, nested, lang, active | {proc}):
                q.spend()
                steps = ((proc, node), *item.steps)
                stores.append(_Write(slots[item.receiver], slots[item.value], item.target, steps, item.source))
        else:
            _need(node.type in {"assignment", "assignment_expression", "assignment_statement"},
                  "expected a direct write or writer call")
            tokens = parts(node)
            _need(len(tokens) == 3 and tokens[1].type == "=", "expected a plain component write")
            left, _, right = tokens
            if lang == "go":
                left, right = _one(left), _one(right)
            _need(left.type in (_ACCESS | {"field_access", "member_expression", "field_expression"})
                  and len(children(left)) == 2)
            dest = _slot(params, children(left)[0])
            src = _slot(params, right)
            _need(dest != src, "expected separate scalar and receiver parameters")
            stores.append(_Write(dest, src, left, ((proc, None),), right))
        if len(stores) > 32:
            raise Exhausted("writer summary limit exceeded")
    if len(q.writers) >= 32:
        raise Exhausted("writer summary capacity exceeded")
    q.writers[proc] = tuple(stores)
    return q.writers[proc]


def _resolve(q, node, lang):
    _need(lang in LANGUAGES, "expected reference-like local storage")
    _, args = call(node, lang)
    _need(1 <= len(args) <= 8 and all(n.type == "identifier" for n in args),
          "expected plain actuals for a component writer")
    target = q.callers.resolver.resolve(q.file, node)
    _need(target.file == q.file and target.arguments == args and target.unit != q.unit.node,
          "expected a direct same-file component writer")
    return target, args


def _key(prefix, record, target):
    if prefix.query.storage == "fields":
        from .operand_fields import component
        pair = component(target, prefix.lang)
        _need(pair and pair[1] is not None, "expected a literal writer field")
        key = pair[1]
        prefix.verify(record, key)
        return key
    _need(target.type in _ACCESS and not any(t.type in {",", "optional_chain", "?."} for t in target.children))
    key = _number(children(target)[1])
    _need(key is not None and record.length is not None and key < record.length,
          "expected a fixed in-range writer index")
    return key


def apply(prefix, node):
    q = prefix.query
    target, args = _resolve(q, node, prefix.lang)
    slots = [prefix.bindings.declaration(n) for n in args]
    if getattr(q, "class_inputs", None) and (q.file, q.unit.node) == q.boundary:
        from .entry_fields import read
        for i, arg in enumerate(args):
            if slots[i] is None and (source := read(q, arg)):
                slots[i] = source[1][0][0]
    _need(all(s is not None for s in slots), "unbound writer input")
    for effect in _summary(q, target, prefix.lang, set()):
        q.spend(1 + len(effect.steps))
        src, dest = slots[effect.value], slots[effect.receiver]
        _need(dest in prefix.objects and src not in prefix.objects, "expected local receiver and scalar input")
        record = prefix.objects[dest][0]
        _need(not record.by_value, "expected shared reference storage")
        setter = None
        if effect.target.type == "method_invocation":
            from .record_accessors import delegated
            setter = delegated(record, effect.target)
            key = setter.key
        else:
            key = _key(prefix, record, effect.target)
        if key not in record.cells and len(record.cells) >= 64:
            raise Exhausted("component write limit exceeded")
        # The definition is visible in caller order at this call. Retain
        # the precise lvalue and actual argument sites as additional evidence.
        item = (args[effect.value], node)
        record.cells[key] = item
        q.writer_sites += len(effect.steps)
        if q.writer_sites > 256:
            raise Exhausted("component writer evidence limit exceeded")
        if not hasattr(prefix, "written"):
            prefix.written = {}
        prefix.written[id(item)] = (item, effect, args[effect.receiver], setter)


def record(prefix, values, row):
    paths = []
    for value in values:
        if hasattr(prefix, "setters") and id(value) in prefix.setters:
            from .record_accessors import evidence
            paths.append(evidence(prefix, value))
            continue
        if hasattr(prefix, "links") and id(value) in prefix.links.written:
            paths.append(prefix.links.writer(value))
            continue
        if hasattr(prefix, "initializers") and id(value) in prefix.initializers:
            from .record_constructor import evidence
            paths.append(evidence(prefix.query.file, prefix.initializers[id(value)]))
            continue
        if not hasattr(prefix, "written") or id(value) not in prefix.written:
            paths.append(None)
            continue
        (_, outer), effect, arg, setter = prefix.written[id(value)]
        file, steps = prefix.query.file, []
        for proc, nested in effect.steps:
            steps.append(dict(call=_at(file, outer), helper=_at(file, proc)))
            outer = nested
        store = effect.target if setter is None else effect.target.child_by_field_name("name")
        evidence = dict(input=_at(file, value[0]), receiver=_at(file, arg),
                        store=_at(file, store), source=_at(file, effect.source), path=steps)
        if setter:
            from .record_accessors import declaration
            evidence["delegated"] = declaration(file, setter)
        paths.append(evidence)
    row["valueWrites"] = paths
