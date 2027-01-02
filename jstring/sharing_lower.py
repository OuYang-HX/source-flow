"""Lower only the prefix and the concrete helper invocations it reaches.

Calls share a heap. Local slots belong to one frame and are resolved by
declaration, not by spelling. The proof contains locations, never source text.
"""
from . import handle_syntax, object_syntax as syntax, sharing_collections, sharing_fields
from .decision_errors import Unsupported
from .direct_calls import IndexLimit, parameters
from .event_order import _Unknown
from .model import children
from .object_sharing import _ARRAYS, _INDEX, _NUMBERS, _bounded, _need
from .range_links import declarations, path
from .sharing_program import notes, replay
from .shape_schema import digest
from .structure import function_name, position

_CALLS = {"call", "call_expression", "method_invocation"}


def _statements(body, lang):
    rows = children(body)
    if lang == "go" and len(rows) == 1 and rows[0].type == "statement_list":
        return children(rows[0])
    return rows


def _ordinary(fn, lang):
    _bounded(fn.descendant_count <= 4096 and fn.end_byte - fn.start_byte <= 65536)
    if lang == "java":
        mods = next((c for c in fn.children if c.type == "modifiers"), None)
        _need(mods and any(c.type == "static" for c in mods.children)
              and all(c.type in ("public", "private", "protected", "static", "final", "strictfp")
                      or c.is_extra for c in mods.children), "expected an ordinary static helper")
    if lang == "go":
        # Go arrays are copied by value. A slice is a distinct model.
        from .fixed_sharing import go_fixed
        _need(not go_fixed(fn), "fixed arrays use value semantics")
    pending = [fn.child_by_field_name("body")]
    while pending:
        item = pending.pop()
        _need(item and item.type not in {"global_statement", "nonlocal_statement", "function_declaration",
              "function_definition", "class_definition", "with_statement", "yield", "yield_expression",
              "await_expression", "decorated_definition", "generator_function_declaration"},
              "ambiguous or deferred function scope")
        if item.type == "identifier":
            _need(item.text.isascii() and b"\\" not in item.text)
        pending.extend(children(item))


class Lower:
    def __init__(self, view, lang, table, links, policy=None):
        self.policy = policy
        self.labels = {}
        self.view, self.lang = view, lang
        self.table, self.links = table, links
        self.remaining, self.calls = 768, 0

    def charge(self, depth):
        self.remaining -= 1
        _bounded(depth <= 24 and self.remaining >= 0)

    def frame(self, fn, stack, depth):
        _need(fn not in stack, "recursive sharing helper")
        _bounded(len(stack) < 8)
        _ordinary(fn, self.lang)
        unit = self.view._unit(fn, self.lang)
        bindings = unit.bindings
        locals_ = bindings.locals_in_order()
        _bounded(len(locals_) <= 96)
        slots = {decl: i for i, (decl, *_) in enumerate(locals_)}
        names = {decl.text for decl in slots}
        args = parameters(fn, self.lang)
        _bounded(len(args) <= 8)
        _need(all(p in slots for p in args), "unresolved helper parameters")
        data = dict(scope=position(fn), parameters=[slots[p] for p in args],
                    declarations=[position(decl) for decl in slots])
        if self.links is not None:
            data["file"] = path(self.links.file_of(fn))
        return Frame(self, fn, bindings, slots, names, data, stack + (fn,), depth)


class Frame:
    def __init__(self, program, fn, bindings, slots, names, data, stack, depth):
        self.program, self.fn, self.bindings = program, fn, bindings
        self.lang, self.slots, self.names = program.lang, slots, names
        self.data, self.stack, self.depth = data, stack, depth

    def slot(self, node):
        decl = self.bindings.declaration(node)
        _need(decl in self.slots, "unresolved helper binding")
        return self.slots[decl]

    def invoke(self, node, depth):
        p = self.program
        p.calls += 1
        _bounded(p.calls <= 32)
        if p.links is not None:
            fn, _, args = p.links.resolve(self.fn, node, self.names)
        else:
            name, args = handle_syntax.call(node, self.lang)
            fn = p.table.get(name.decode())
            _need(fn is not None and name not in self.names, "missing or shadowed sharing helper")
        child = p.frame(fn, self.stack, depth + 1)
        _need(len(args) == len(child.data["parameters"]), "helper arity mismatch")
        actual = [self.term(arg, depth + 1) for arg in args]
        rows = _statements(child.bindings.body, self.lang)
        result = None
        if rows and rows[-1].type == "return_statement":
            actions = syntax.statement(rows.pop(), self.lang)
            _need(len(actions) == 1 and actions[0].kind == "return")
            result = actions[0].value
        child.lower(rows)
        if result:
            child.data["result"] = child.term(result, child.depth)
        attrs = {}
        if p.policy is not None:
            name = function_name(fn, self.lang)
            _need(name and name != p.policy["marker"], "expected a distinct annotation")
            attrs["writerRole"] = name == p.policy.get("writer")
        return dict(op="call", at=position(node), arguments=actual, callee=child.data, **attrs)

    def builtin(self, node, name):
        target = node.child_by_field_name("function")
        if not target or target.type != "identifier" or target.text != name or name in self.names:
            return False
        p = self.program
        if p.links is not None:
            return not p.links.declares(self.fn, name)
        return name.decode() not in p.table

    def element(self, node, depth):
        fields = sharing_fields.access(self, node, depth)
        if fields is not None:
            return fields
        _need(node.type in _INDEX)
        pair = syntax.access(node, self.lang)
        _need(pair and not node.child_by_field_name("optional_chain")
              and not any(c.type == "," for c in node.children), "unresolved array index")
        owner, literal = pair
        sub = node.child_by_field_name("subscript" if self.lang == "python" else "index")
        _need(sub and len(children(node)) == 2)
        if literal and literal.isascii() and literal.isdecimal():
            _need(len(literal) < 4, "unconfirmed element position")
            index = int(literal)
        else:
            index = self.term(sub, depth+1)
        return dict(base=self.term(owner, depth+1), index=index)

    def term(self, node, depth):
        self.program.charge(depth)
        node = syntax.unwrap(node)
        at = position(node)
        if node.type == "identifier":
            return dict(op="load", at=at, slot=self.slot(node))
        if node.type in ("true", "false", "boolean_literal"):
            _need(node.text in (b"true", b"false", b"True", b"False"))
            return dict(op="boolean", at=at, value=node.text in (b"True", b"true"))
        if node.type in ("binary_expression", "comparison_operator", "boolean_operator",
                         "unary_expression", "not_operator", "unary_operator"):
            from .sharing_guards import logic
            if test := logic(self, node, depth):
                return test
        if node.type in _NUMBERS:
            data = dict(op="scalar", at=at)
            raw = node.text
            if (len(raw) <= 3 and raw.isdigit() and (raw == b"0" or not raw.startswith(b"0"))
                    and int(raw) <= 127):
                data["ordinal"] = int(raw)
            return data
        if node.type in ("object", "dictionary"):
            return sharing_fields.literal(self, node, depth)
        if node.type == "member_expression":
            field = sharing_fields.access(self, node, depth)
            if field is not None:
                return dict(op="get", at=at, **field)
        if node.type in ("field_access", "member_expression"):
            pair = syntax.access(node, self.lang)
            _need(pair and pair[1] == "length" and self.lang not in ("go", "python"),
                  "expected built-in array length")
            return dict(op="length", at=at, base=self.term(pair[0], depth+1))
        if node.type in _CALLS and self.lang == "go" and self.builtin(node, b"copy"):
            _, args = handle_syntax.call(node, self.lang)
            _need(len(args) == 2 and depth == self.depth, "expected a standalone slice copy")
            return dict(op="mutate", method="copy", at=at, base=self.term(args[0], depth+1),
                        arguments=[self.term(args[1], depth+1)])
        if (node.type in _CALLS and self.lang in ("go", "python") and self.builtin(node, b"len")):
            _, args = handle_syntax.call(node, self.lang)
            _need(len(args) == 1, "expected one array argument")
            return dict(op="length", at=at, base=self.term(args[0], depth+1))
        if node.type in ("binary_expression", "binary_operator"):
            sign = node.child_by_field_name("operator")
            left, right = node.child_by_field_name("left"), node.child_by_field_name("right")
            _need(sign and sign.type in ("+", "-") and left and right, "expected integer addition or subtraction")
            return dict(op="arithmetic", at=at, sign=sign.type,
                        left=self.term(left, depth+1), right=self.term(right, depth+1))
        if node.type == "slice_expression":
            from .sharing_views import lower
            return lower(self, node, depth)
        if node.type in _INDEX:
            copied = sharing_collections.slice_copy(self, node, depth)
            return copied or dict(op="get", at=at, **self.element(node, depth))
        if node.type in _ARRAYS:
            expanded = sharing_collections.spread(self, node, depth)
            if expanded:
                return expanded
            if self.lang == "go":
                hint = node.child_by_field_name("type")
                _need(hint and hint.type == "slice_type", "expected a Go slice")
            if node.type == "array_creation_expression":
                _need(node.child_by_field_name("value"), "expected explicit array contents")
            members = syntax.members(node, self.lang)
            _need(members is not None and all(k == str(i) for i, (k, _) in enumerate(members)))
            _need(self.lang != "go" or members, "empty slice has no mutable elements")
            return dict(op="new", at=at, items=[self.term(x, depth+1) for _, x in members])
        if node.type in _CALLS:
            copied = sharing_collections.method(self, node, depth)
            if copied:
                return copied
            # Do not choose an ordering for Go subexpressions with competing effects.
            _need(self.lang != "go" or depth == self.depth, "nested Go call evaluation order")
            return self.invoke(node, depth)
        raise Unsupported("unsupported helper expression")

    def lower(self, rows):
        self.data["steps"] = self.block(rows, 0)

    def block(self, rows, nesting):
        _bounded(len(rows) <= 128 and nesting <= 8)
        steps = []
        for row in rows:
            if row.type in ("if_statement", "return_statement"):
                from .sharing_guards import statement
                steps.append(statement(self, row, nesting))
                continue
            for action in syntax.statement(row, self.lang):
                self.program.charge(self.depth)
                _need(action.value and not action.compound and action.kind in ("bind", "store", "expr"),
                      "expected straight-line helper assignments and calls")
                if (self.program.policy is not None and action.kind == "expr"
                        and action.value.type in _CALLS):
                    name = action.value.child_by_field_name("name" if self.lang == "java" else "function")
                    if name and name.text == self.program.policy["marker"].encode():
                        key, args = handle_syntax.call(action.value, self.lang)
                        _need(len(self.stack) == 1 and key not in self.names and len(args) == 1,
                              "expected a direct, unshadowed annotation in the observed function")
                        steps.append(dict(op="mark", at=position(action.value),
                                          value=self.term(args[0], self.depth+1)))
                        continue
                value = self.term(action.value, self.depth)
                if action.kind == "expr":
                    _need(value["op"] in ("call", "mutate"), "expected a helper or array update")
                    steps.append(value)
                elif action.kind == "bind":
                    steps.append(dict(op="bind", at=position(action.target), slot=self.slot(action.target),
                                      value=value))
                else:
                    _need(self.lang != "go" or value["op"] not in ("call", "mutate"), "Go assignment evaluation order")
                    steps.append(dict(op="put", at=position(action.target), value=value,
                                      **self.element(action.target, self.depth)))
        return steps


def prefix_program(view, file, lang, anchor, stmt, exprs, mode, prefix=None, policy=None):
    table, expansion = declarations(view.evaluator, file, lang, anchor, dict(helpers=mode))
    program = Lower(view, lang, table, expansion.links, policy)
    root = program.frame(anchor, (), 0)
    if prefix is None:
        seq = _statements(root.bindings.body, lang)
        _need(stmt in seq, "expected observation in the procedure body")
        prefix = seq[:seq.index(stmt)]
    root.lower(prefix)
    root.data["sites"] = [position(expr) for expr in exprs]
    root.data["values"] = [root.term(x, 1 if lang == "go" and len(exprs)>1 else 0) for x in exprs]
    return root


def solve(view, file, flow, node, stmt, prefix, exprs, pick, decl, selection, origin_arg, mode, inputs=None):
    lang, anchor = flow.lang, flow.unit.node
    try:
        root = prefix_program(view, file, lang, anchor, stmt, exprs, mode, prefix)
        if inputs is not None:
            root.data["inputs"] = inputs
        extra = {}
        if origin_arg is None:
            _need(decl in root.slots)
            root.data["originSlot"] = root.slots[decl]
        else:
            extra.update(originArgument=origin_arg, argumentCount=len(exprs))
        if selection == "argument":
            extra["argument"] = pick
        result = dict(kind="object-sharing", status="solved", complete=True, reasons=[], helpers=mode,
                      assumptions=notes(mode, origin_arg is not None), site=position(node), selection=selection,
                      value=position(exprs[pick]), origin=position(decl), scope=position(anchor),
                      helperTrace=root.data, **extra)
        result.update(replay(result, lang, file, redact=True))
        if "records" in result:
            result["assumptions"] = notes(mode, origin_arg is not None, True)
        result["evidenceTag"] = digest(result)
        return result
    except IndexLimit as exc:
        from .decision_errors import Exhausted
        raise Exhausted("declaration index limit exceeded") from exc
    except _Unknown as exc:
        raise Unsupported("unsupported or ambiguous sharing helper scope") from exc
