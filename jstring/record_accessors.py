"""Derive tiny getter / setter summaries from the body, never from naming conventions."""
from dataclasses import dataclass

from .argument_sources import _at
from .decision_errors import Exhausted
from .direct_calls import arguments, parameters
from .guards import _strip
from .model import children
from .operand_cells import _need
from .predicates import parts
from .symbols import _modifiers


@dataclass(frozen=True, slots=True)
class _Accessor:
    method: object
    key: str
    field: object
    parameter: object = None
    source: object = None


def _field(expr, declared, parameter=None):
    if expr.type == "field_access":
        seq = children(expr)
        _need(len(seq) == 2 and seq[0].type == "this", "expected a direct receiver field")
        expr = seq[1]
    else:
        _need(not parameter or expr.text != parameter.text, "accessor parameter shadows field")
    _need(expr.type == "identifier" and expr.text.decode() in declared, "unconfirmed accessor field")
    key = expr.text.decode()
    _need(not isinstance(declared[key][1], bytes), "expected a scalar accessor")
    return key, expr, declared[key][0].parent.parent.child_by_field_name("type").text


def _summary(method, declared):
    get = method.child_by_field_name
    _need(_modifiers(method) <= {"public", "private", "protected", "final"}
          and all(c.type in {"modifiers", "identifier", "formal_parameters", "block",
                              "integral_type", "boolean_type", "void_type", "type_identifier"}
                  for c in children(method)) and get("body"), "unsupported method on a record")
    args = parameters(method, "java")
    body = children(get("body"))
    _need(len(body) == 1 and len(children(body[0])) == 1, "expected a one-statement accessor")
    stmt, expr = body[0], children(body[0])[0]
    if not args and stmt.type == "return_statement":
        key, field, typ = _field(_strip(expr), declared)
        _need(get("type").text == typ)
        return _Accessor(method, key, field)
    _need(len(args) == 1 and stmt.type == "expression_statement" and get("type").type == "void_type"
          and expr.type == "assignment_expression", "expected a simple accessor")
    seq = parts(expr)
    _need(len(seq) == 3 and seq[1].type == "=" and seq[2].type == "identifier"
          and seq[2].text == args[0].text and args[0].parent.type == "formal_parameter"
          and not args[0].parent.child_by_field_name("dimensions"), "unsupported setter")
    key, field, typ = _field(seq[0], declared, args[0])
    _need(args[0].parent.child_by_field_name("type").text == typ)
    return _Accessor(method, key, field, args[0], seq[2])


def summaries(methods, declared):
    if len(methods) > 32:
        raise Exhausted("record accessor limit exceeded")
    table = {}
    for method in methods:
        key = method.child_by_field_name("name").text
        _need(key not in table, "ambiguous record accessor")
        table[key] = _summary(method, declared)
    return table


def delegated(record, call):
    """Bind a direct helper's formal receiver after substituting the actual allocation."""
    name = call.child_by_field_name("name")
    target = getattr(record, "accessors", {}).get(name.text)
    _need(target and target.parameter is not None, "unconfirmed delegated write")
    return target


def declaration(file, target):
    return dict(method=_at(file, target.method), parameter=_at(file, target.parameter),
                field=_at(file, target.field), source=_at(file, target.source))


def _lookup(prefix, call, writing):
    get = call.child_by_field_name
    obj, name = get("object"), get("name")
    _need(obj and name and children(call) == [obj, name, get("arguments")])
    if hasattr(prefix, "links"):
        record, via, steps = prefix.links.resolve(obj)
    else:
        slot = prefix.bindings.declaration(obj) if obj.type == "identifier" else None
        _need(slot in prefix.objects, "expected a known local accessor receiver")
        record, via = prefix.objects[slot]
        steps = ()
    target = getattr(record, "accessors", {}).get(name.text)
    _need(target and (target.parameter is not None) == writing, "unresolved local accessor")
    args = arguments(call, "java")
    _need(len(args) == int(writing), "incorrect accessor arity")
    prefix.query.spend()
    return record, target, via, steps, args


def read(prefix, node, row):
    prefix.getter = node
    prefix.before(node)
    record, target, via, steps, _ = _lookup(prefix, node, False)
    key, file = target.key, prefix.query.file
    prefix.verify(record, key)
    _need(key in record.cells, "uninitialized field")
    row.update(allocation=_at(file, record.site), receiver=_at(file, via),
               member=_at(file, node.child_by_field_name("name")),
               getter=dict(method=_at(file, target.method), field=_at(file, target.field)))
    if steps:
        row["receiverLinks"] = prefix.links.capture(steps)
    return "field", prefix.sources(record.cells[key], row)


def write(prefix, call):
    record, target, _, steps, args = _lookup(prefix, call, True)
    prefix.check(args[0])
    item = args[0], call
    record.cells[target.key] = item
    if not hasattr(prefix, "setters"):
        prefix.setters = {}
    prefix.setters[id(item)] = item, target, steps


def evidence(prefix, item):
    file = prefix.query.file
    _, target, steps = prefix.setters[id(item)]
    result = dict(kind="setter", input=_at(file, item[0]), **declaration(file, target))
    if steps:
        result["links"] = prefix.links.capture(steps)
    return result
