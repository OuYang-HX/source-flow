"""Small, closed Java write sets. Locks travel with the lexical path to each write."""
from .class_state import _flags, _literal, _name, _storage
from .member_paths import MAX_METHODS, bound, need
from .model import children
from .predicates import parts
from .serial_fields import _ACCESS
from .structure import position

MAX_DEPTH = 12


def _unwrap(node):
    while node.type == "parenthesized_expression":
        node = children(node)[0]
    return node


def _member(node, owner):
    target = _unwrap(node)
    if target.type == "field_access":
        base = target.child_by_field_name("object")
        need(base.type == "identifier" and base.text == owner, "expected the declaring class")
        target = target.child_by_field_name("field")
    need(target.type == "identifier", "expected a direct field")
    return target.text


def _fresh(node, kind):
    need(node and node.type == "object_creation_expression" and
         [c.type for c in children(node)] == ["type_identifier", "argument_list"] and
         node.child_by_field_name("type").text == kind and not children(node.child_by_field_name("arguments")),
         "expected simple, fresh construction")


def _fields(items, owner):
    fields, stable = {}, {}
    for decl in items:
        if decl.type == "method_declaration":
            continue
        need(decl.type == "field_declaration", "unexpected class member")
        mods = _flags(decl, _ACCESS | {"static", "final", "volatile"})
        kind = decl.child_by_field_name("type")
        variables = [v for v in children(decl) if v.type == "variable_declarator"]
        need("static" in mods and len(variables) == 1, "expected a single static declaration")
        var = variables[0]
        name = _name(var).text
        need(not var.child_by_field_name("dimensions") and name != owner and name not in fields)
        fields[name] = (decl, kind, "volatile" in mods)
        value = var.child_by_field_name("value")
        if "final" in mods:
            need("private" in mods and kind.type == "type_identifier" and kind.text == b"Object")
            _fresh(value, kind.text)
            stable[name] = position(decl)
        else:
            need(value is None, "expected default initialization")
    return fields, stable


def _lock(node, owner, stable, static):
    target = _unwrap(children(node)[0])
    lock = dict(site=position(node))
    if target.type == "class_literal":
        need(len(children(target)) == 1 and children(target)[0].type == "type_identifier"
             and children(target)[0].text == owner, "expected this class literal")
        return dict(lock, kind="class")
    if target.type == "this":
        need(not static)
        return dict(lock, kind="instance")
    name = _member(target, owner)
    need(name in stable, "unresolved or mutable monitor")
    return dict(lock, kind="field", declaration=stable[name])


def _check(test, owner):
    expr = _unwrap(test)
    row = parts(expr)
    need(expr.type == "binary_expression" and len(row) == 3 and row[1].type == "==",
         "expected a null check")
    a, b = _unwrap(row[0]), _unwrap(row[2])
    if a.type == "null_literal":
        a, b = b, a
    need(b.type == "null_literal")
    return _member(a, owner)


def _method(method, owner, fields, stable, lazy):
    flags = _flags(method, _ACCESS | {"static", "synchronized", "final"})
    static = "static" in flags
    get = method.child_by_field_name
    need(get("type").type == "void_type" and not get("type_parameters") and get("body"))
    params = {}
    for param in children(get("parameters")):
        need(param.type == "formal_parameter")
        _flags(param, {"final"})
        name = _name(param)
        need(name.text not in params and name.text not in fields and name.text != owner, "ambiguous parameter")
        params[name.text] = _storage(name)
    initial = []
    if "synchronized" in flags:
        initial.append(dict(kind="class" if static else "instance", site=position(method)))
    writes = []

    def walk(block, locks, checks, depth):
        bound(depth <= MAX_DEPTH)
        need(block.type == "block", "expected a braced statement list")
        for stmt in children(block):
            if stmt.type == "block":
                walk(stmt, locks, checks, depth+1)
            elif stmt.type == "synchronized_statement":
                lock = _lock(stmt, owner, stable, static)
                walk(stmt.child_by_field_name("body"), [*locks, lock], checks, depth+1)
            elif stmt.type == "if_statement":
                need(lazy and not stmt.child_by_field_name("alternative"), "unexpected control flow")
                test = stmt.child_by_field_name("condition")
                check = (_check(test, owner), dict(site=position(test), depth=len(locks)))
                walk(stmt.child_by_field_name("consequence"), locks, [*checks, check], depth+1)
            else:
                need(stmt.type == "expression_statement" and len(children(stmt)) == 1)
                assignment = children(stmt)[0]
                row = parts(assignment)
                need(assignment.type == "assignment_expression" and len(row) == 3 and row[1].type == "=",
                     "expected only simple field writes")
                field = _member(row[0], owner)
                need(field in fields and field not in stable and all(x == field for x, _ in checks))
                decl, kind, volatile = fields[field]
                value = _unwrap(row[2])
                if lazy:
                    need(kind.type == "type_identifier")
                    _fresh(value, kind.text)
                else:
                    need(kind.text == b"int" and not volatile, "expected ordinary static int")
                    need((params.get(value.text) if value.type == "identifier" else _literal(value)) == "int")
                point = dict(site=position(assignment), method=position(method), static=static,
                             locks=locks, checks=[item for _, item in checks])
                writes.append((field, assignment, point))
                bound(len(writes) <= 64)

    walk(get("body"), initial, [], 0)
    return writes


def extract(node, lazy, pair):
    need(node.type == "assignment_expression", "select the whole assignment")
    cls = node
    for _ in range(2*MAX_DEPTH+8):
        if cls.type == "class_declaration":
            break
        cls = cls.parent
        need(cls)
    bound(cls.type == "class_declaration" and cls.descendant_count <= 4096 and
          cls.end_byte-cls.start_byte <= 65536)
    need(not cls.has_error and cls.parent.type == "program" and
         all(c.type in ("modifiers", "identifier", "class_body") for c in children(cls)),
         "expected a plain top-level class")
    _flags(cls, {"public", "final"})
    owner = _name(cls).text
    items = children(cls.child_by_field_name("body"))
    bound(len(items) <= 64)
    fields, stable = _fields(items, owner)
    names, writes = set(), []
    for method in (m for m in items if m.type == "method_declaration"):
        name = _name(method).text
        need(name not in names, "ambiguous method")
        names.add(name)
        bound(len(names) <= MAX_METHODS)
        writes.extend(_method(method, owner, fields, stable, lazy))
        bound(len(writes) <= 64)
    selected = next(((field, point) for field, expr, point in writes if expr == node), None)
    need(selected, "missing direct write")
    field, point = selected
    others = [p for name, expr, p in writes if field == name and expr != node]
    need(len(others) == int(pair), "unexpected writer count")
    if pair:
        need(others[0]["method"] != point["method"], "expected two separate writers")
        point["peer"] = others[0]
    decl, _, volatile = fields[field]
    return dict(point, owner=position(cls), field=position(decl), volatile=volatile)
