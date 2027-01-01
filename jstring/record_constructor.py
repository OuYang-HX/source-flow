"""Java records in the ordinary class sense, with a single field-copy constructor."""
from .argument_sources import _at
from .direct_calls import parameters
from .model import children
from .operand_cells import _need
from .predicates import parts


def populate(prefix, record, ctor):
    """Transfer explicit arguments into this allocation, in body order."""
    args = children(record.site.child_by_field_name("arguments"))
    params = parameters(ctor, "java")
    _need(1 <= len(args) == len(params) <= 8 and not ctor.child_by_field_name("type_parameters"),
          "expected one positional record constructor")
    slots = {}
    for i, (arg, param) in enumerate(zip(args, params, strict=True)):
        _need(param.parent.type == "formal_parameter" and not param.parent.child_by_field_name("dimensions")
              and param.text not in slots and arg.type in {
                  "identifier", "decimal_integer_literal", "null_literal", "true", "false", "string_literal"},
              "expected plain constructor arguments")
        typ = param.parent.child_by_field_name("type").text
        if typ in {b"int", b"boolean", b"String"}:
            _need(arg.type != "identifier" or prefix.bindings.declaration(arg) not in prefix.objects,
                  "cannot store a container as a scalar")
        else:
            _need(hasattr(prefix, "links") and arg.type == "identifier", "expected a verified record argument")
            from .record_links import _check_type
            _check_type(prefix.links.resolve(arg)[0], typ)
        slots[param.text] = i
    statements = children(ctor.child_by_field_name("body"))
    _need(1 <= len(statements) <= 32, "expected a short field-copy constructor")
    for stmt in statements:
        prefix.query.spend()
        terms = children(stmt)
        _need(stmt.type == "expression_statement" and len(terms) == 1
              and terms[0].type == "assignment_expression", "expected constructor field writes")
        nodes = parts(terms[0])
        _need(len(nodes) == 3 and nodes[1].type == "=", "expected scalar constructor assignment")
        left, _, right = nodes
        if left.type == "field_access":
            pair = children(left)
            _need(len(pair) == 2 and pair[0].type == "this", "ambiguous constructor target")
            dest = pair[1]
        else:
            _need(left.type == "identifier" and left.text not in slots, "constructor parameter rebind")
            dest = left
        key = dest.text.decode()
        _need(key in record.declared and right.type == "identifier" and right.text in slots,
              "expected a direct parameter-to-field copy")
        i = slots[right.text]
        field = record.declared[key][0].parent.parent
        _need(field.child_by_field_name("type").text == params[i].parent.child_by_field_name("type").text,
              "unsupported field conversion")
        if isinstance(record.declared[key][1], bytes):
            prefix.links.write(record, key, args[i], left, ctor)
            continue
        item = (args[i], record.site)
        record.cells[key] = item
        if not hasattr(prefix, "initializers"):
            prefix.initializers = {}
        prefix.initializers[id(item)] = (item, ctor, params[i], left, right)


def evidence(file, data):
    (arg, _), ctor, param, left, right = data
    return dict(kind="construction", input=_at(file, arg), constructor=_at(file, ctor),
                parameter=_at(file, param), store=_at(file, left), source=_at(file, right))
