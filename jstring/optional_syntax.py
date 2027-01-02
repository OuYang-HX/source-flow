"""Lower a bounded prefix of by-value optional bindings into a replayable program."""
from .argument_sources import _CALL
from .arguments import _at
from .decision_errors import Exhausted
from .direct_calls import arguments
from .handle_guards import _unwrap, split
from .handle_syntax import call, identifier, procedure
from .optional_links import Links, helper
from .model import children
from .name_checks import _ECMA, _check
from .predicates import parts
from .storage_branches import _bare_return
from .ticket_returns import _one, _return_expression


_SHAPE = "expected an ordinary local optional value"
_TEST = "expected a direct presence check on a known optional value"
_EMPTY = {"java": b"null", "python": b"None", "go": b"nil", "cpp": b"nullptr",
          "c": b"0", "rust": b"None", **dict.fromkeys(_ECMA, b"null")}


def limit(test):
    if not test:
        raise Exhausted("optional value analysis limit exceeded")


def _binding(stmt, lang):
    """Return a name, initializer and binding mode. No destructuring or writes via references."""
    if stmt.type == "expression_statement":
        stmt = _one(stmt)
    tokens = parts(stmt)
    if stmt.type in {"assignment_expression", "assignment", "assignment_statement", "short_var_declaration"}:
        short = stmt.type == "short_var_declaration"
        _check(len(tokens) == 3 and tokens[1].type == (":=" if short else "="), _SHAPE)
        left, right = tokens[0], tokens[2]
        if lang == "go":
            left, right = _one(left), _one(right)
        return left, right, "bind" if lang == "python" else "new" if short else "assign"
    if stmt.type == "let_declaration" and lang == "rust":
        target, value = stmt.child_by_field_name("pattern"), stmt.child_by_field_name("value")
        mutable = tokens[1].type == "mutable_specifier"
        typ = stmt.child_by_field_name("type")
        _check(target and value and tokens[-3].type == "=" and tokens[-2] == value
               and tokens[1 + int(mutable)] == target and len(tokens) == 5 + int(mutable) + 2 * bool(typ)
               and (not typ or typ.text.replace(b" ", b"") == b"Option<i32>"), _SHAPE)
        return target, value, "new" if mutable else "fixed"
    if lang in {"c", "cpp"} and stmt.type == "declaration":
        typ, dec = stmt.child_by_field_name("type"), stmt.child_by_field_name("declarator")
        _check(typ and typ.type == "primitive_type" and typ.text == b"int" and dec
               and children(stmt) == [typ, dec] and dec.type == "init_declarator", _SHAPE)
        ptr, value = dec.child_by_field_name("declarator"), dec.child_by_field_name("value")
        _check(ptr and ptr.type == "pointer_declarator" and value and len(parts(ptr)) == 2
               and len(parts(dec)) == 3 and parts(dec)[1].type == "=", _SHAPE)
        return _one(ptr), value, "new"
    if lang == "java" and stmt.type == "local_variable_declaration":
        typ, dec = stmt.child_by_field_name("type"), stmt.child_by_field_name("declarator")
        fixed = tokens[0].type == "modifiers"
        _check(typ and typ.type == "type_identifier" and dec and (not fixed or tokens[0].text == b"final")
               and children(stmt)[int(fixed):] == [typ, dec], _SHAPE)
    elif lang in _ECMA and stmt.type == "lexical_declaration":
        _check(tokens[0].type in {"let", "const"}, _SHAPE)
        dec, fixed = _one(stmt), tokens[0].type == "const"
    else:
        _check(False, _SHAPE)
    left, value, annotation = (dec.child_by_field_name(k) for k in ("name", "value", "type"))
    _check(left and value and children(dec) == [left, *([annotation] if annotation else []), value], _SHAPE)
    return left, value, "fixed" if fixed else "new"


def _contains(outer, inner):
    return outer.start_byte <= inner.start_byte and inner.end_byte <= outer.end_byte


def _external(fn, names):
    # A binding later in a function can also change earlier resolution (Python, JS).
    pending = [fn]
    while pending:
        item = pending.pop()
        if item.type == "identifier" and item.text in names:
            parent = item.parent
            _check(parent.type in _CALL and item == (parent.child_by_field_name("function")
                   or parent.child_by_field_name("name")), "possible local marker binding")
        pending.extend(children(item))


def _returns(stmt, lang):
    if lang == "rust" and stmt.type == "expression_statement":
        stmt = _one(stmt)
    return stmt.type == ("return_expression" if lang == "rust" else "return_statement")


class Lower:
    def __init__(self, flow, file, node, unit, contract):
        self.file, self.lang, self.target = file, unit.lang, node
        self.provider = contract["provider"].encode("ascii")
        self.observer, self.args = call(node, self.lang)
        self.index = contract["argument"]
        _check(self.observer != self.provider and self.index < len(self.args) <= 8, _SHAPE)
        fn = unit.node
        self.links = Links(flow.ev, file, self.lang, fn, contract.get("helpers"))
        self.root, self.stack = self, (fn,)
        markers = {self.provider, self.observer}
        if self.lang in {"go", "rust"}:
            empty = _EMPTY[self.lang]
            _check(empty not in markers, "reserved empty marker")
            markers.add(empty)
        self.markers = markers
        self.links.check_markers(fn, markers)
        params, self.rows, _ = procedure(fn, self.lang, False)
        _check(not params, "expected a parameterless drawing procedure")
        _external(fn, markers)
        self.locals, self.fixed, self.count = {}, set(), 0

    @classmethod
    def frame(cls, parent, file, fn, params):
        child = cls.__new__(cls)
        child.file, child.lang, child.target = file, parent.lang, None
        child.links, child.stack, child.root = parent.links, (*parent.stack, fn), parent.root
        child.markers, child.provider = parent.markers, parent.provider
        child.links.check_markers(fn, child.markers)
        _external(fn, child.markers)
        child.locals = {identifier(p, child.lang): i for i, p in enumerate(params)}
        child.fixed = set(child.locals) if child.lang == "rust" else set()
        return child

    def invoke(self, node):
        owner = self.stack[-1]
        file, fn, name, args = self.links.resolve(owner, node, self.locals, self.stack)
        if self.lang in _ECMA | {"python"} and self.links.book is None:
            _external(owner, {name})
        params, rows = helper(fn, self.lang)
        _check(len(args) == len(params), "optional helper arity mismatch")
        inputs = [self.value(a) for a in args]
        child = self.frame(self, file, fn, params)
        return dict(op="invoke", site=self.at(node), scope=child.at(fn), arguments=inputs,
                    parameters=[child.at(p) for p in params], body=child.block(rows))

    def at(self, node):
        return _at(self.file, node)

    def slot(self, node):
        name = identifier(node, self.lang)
        _check(name in self.locals, "unknown optional binding")
        return self.locals[name]

    def empty(self, node):
        return node.text == _EMPTY[self.lang] or self.lang == "cpp" and node.text == b"0"

    def value(self, node):
        node = _unwrap(node)
        site = self.at(node)
        if self.empty(node):
            return dict(op="empty", site=site)
        if node.type == "identifier":
            return dict(op="read", slot=self.slot(node), site=site)
        _check(node.type in _CALL, "expected an optional value or direct call")
        fn = node.child_by_field_name("function") or node.child_by_field_name("name")
        if not fn or fn.type != "identifier" or fn.text != self.provider:
            return self.invoke(node)
        name, args = call(node, self.lang)
        _check(name == self.provider and not args, "expected a zero-argument provider")
        self.root.count += 1
        limit(self.root.count <= 8)
        return dict(op="pick", source=self.root.count - 1, site=site)

    def test(self, expr, depth=0):
        limit(depth <= 12)
        lang, node = self.lang, _unwrap(expr)
        tokens = parts(node)
        site = self.at(node)
        if len(tokens) == 2 and tokens[0].type == ("not" if lang == "python" else "!"):
            return dict(op="not", term=self.test(tokens[1], depth + 1), site=site)
        if len(tokens) == 3 and tokens[1].type in {"and", "or", "&&", "||"}:
            return dict(op="and" if tokens[1].type in {"and", "&&"} else "or",
                        left=self.test(tokens[0], depth + 1), right=self.test(tokens[2], depth + 1), site=site)
        if lang == "rust":
            field = node.child_by_field_name("function")
            _check(field and field.type == "field_expression" and not arguments(node, lang), _TEST)
            method = field.child_by_field_name("field")
            _check(method and method.text in {b"is_none", b"is_some"}, _TEST)
            target, some = field.child_by_field_name("value"), method.text == b"is_some"
        else:
            _check(node.type in {"comparison_operator", "binary_expression"} and len(tokens) == 3, _TEST)
            left, op, right = _unwrap(tokens[0]), tokens[1].type, _unwrap(tokens[2])
            if self.empty(left):
                left, right = right, left
            accepted = ({"is", "is not"} if lang == "python" else {"===", "!==", "==", "!="}
                        if lang in _ECMA else {"==", "!="})
            _check(op in accepted and self.empty(right), _TEST)
            target, some = left, op in {"is not", "!=", "!=="}
        return dict(op="some" if some else "none", slot=self.slot(_unwrap(target)), site=site)

    def assign(self, stmt, depth):
        dest, expr, mode = _binding(stmt, self.lang)
        name = identifier(dest, self.lang)
        _check(name != _EMPTY[self.lang], "shadowed empty marker")
        value = self.value(expr)
        if name in self.locals:
            _check(mode in {"assign", "bind"} and name not in self.fixed, "shadowed or fixed optional binding")
            op = "set"
        else:
            _check(mode != "assign" and not depth, "expected an outer optional binding")
            limit(len(self.locals) < 32)
            self.locals[name] = len(self.locals)
            if mode == "fixed":
                self.fixed.add(name)
            op = "init"
        return dict(op=op, slot=self.locals[name], value=value, site=self.at(stmt))

    def block(self, rows, depth=0):
        limit(depth <= 12)
        result = []
        for stmt in rows:
            inside = self.target is not None and _contains(stmt, self.target)
            branch = split(stmt, self.lang, (), classify=self.test,
                           bare_return=self.target is not None, value_return=self.target is None)
            if branch is not None:
                test, _, yes, no = branch
                def arm(items):
                    if inside and not any(_contains(s, self.target) for s in items):
                        return []
                    return self.block(items, depth + 1)
                result.append(dict(op="if", site=self.at(stmt), test=test, yes=arm(yes), no=arm(no)))
            elif inside:
                _check(stmt.type == "expression_statement" and _one(stmt) == self.target,
                       "select a standalone observer call")
                result.append(dict(op="observe", site=self.at(self.target),
                                   values=[self.value(arg) for arg in self.args]))
            elif self.target is None and _returns(stmt, self.lang):
                value = _return_expression(stmt, self.lang)
                result.append(dict(op="return", site=self.at(stmt), value=self.value(value)))
                break
            elif self.target is not None and _bare_return(stmt, self.lang):
                result.append(dict(op="exit", site=self.at(stmt)))
                break
            else:
                result.append(self.assign(stmt, depth))
            if inside:
                break
        return result
