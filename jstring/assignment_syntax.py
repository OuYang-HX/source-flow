"""Single-scope declarations and writes used for a conditional assignment question."""
from .decision_errors import Exhausted, Unsupported
from .handle_guards import _comparison, _unwrap
from .handle_syntax import identifier, request
from .name_checks import _ECMA
from .predicates import parts
from .structure import position
from .ticket_returns import _number, _one


def need(ok, why="expected direct, single-scope local assignments"):
    if not ok:
        raise Unsupported(why)


def bound(ok):
    if not ok:
        raise Exhausted("conditional assignment limit exceeded")


def _declaration(stmt, lang):
    """Return target, optional initializer, pointer and write-once flags."""
    tokens = parts(stmt)
    if tokens and tokens[-1].type == ";":
        tokens = tokens[:-1]
    if lang == "rust" and stmt.type == "let_declaration":
        name = stmt.child_by_field_name("pattern")
        value, typ = stmt.child_by_field_name("value"), stmt.child_by_field_name("type")
        mutable = tokens[1].type == "mutable_specifier"
        need(name and (typ or value) and (not typ or typ.text == b"i32")
             and len(tokens) == 2 + mutable + 2 * bool(typ) + 2 * bool(value)
             and (not value or tokens[-2].type == "="))
        return name, value, False, not mutable
    if lang == "go":
        if stmt.type == "var_declaration":
            decl = _one(stmt)
            fields = parts(decl)
            need(decl.type == "var_spec" and len(fields) in (2, 4) and fields[1].text == b"int")
            if len(fields) == 4:
                need(fields[2].type == "=")
            return fields[0], _one(fields[3]) if len(fields) == 4 else None, False, False
        if stmt.type == "short_var_declaration":
            need(len(tokens) == 3 and tokens[1].type == ":=")
            return _one(tokens[0]), _one(tokens[2]), False, False
    if lang in _ECMA and stmt.type == "lexical_declaration":
        fixed = tokens[0].type == "const"
        need(len(tokens) == 2 and (fixed or tokens[0].type == "let"))
        decl = _one(stmt)
        name, typ, value = (decl.child_by_field_name(key) for key in ("name", "type", "value"))
        need(name and (not fixed or value) and (not typ or _number(typ))
             and len(parts(decl)) == 1 + bool(typ) + 2 * bool(value))
        return name, value, False, fixed
    if lang == "java" and stmt.type == "local_variable_declaration":
        fixed = tokens[0].type == "modifiers"
        if fixed:
            need(tokens[0].text == b"final")
            tokens = tokens[1:]
        need(len(tokens) == 2 and tokens[0].text == b"int" and tokens[1].type == "variable_declarator")
        decl = tokens[1]
        need(not decl.child_by_field_name("dimensions"))
        return decl.child_by_field_name("name"), decl.child_by_field_name("value"), False, fixed
    if lang in {"c", "cpp"} and stmt.type == "declaration":
        need(len(tokens) == 2 and tokens[0].text == b"int")
        target, value = tokens[1], None
        if target.type == "init_declarator":
            fields = parts(target)
            need(len(fields) == 3 and fields[1].type == "=")
            target, value = fields[0], fields[2]
        pointer = target.type == "pointer_declarator"
        if pointer:
            need(len(parts(target)) == 2 and parts(target)[0].type == "*")
            target = _one(target)
        return target, value, pointer, False
    return None


def _assignment(stmt, lang):
    outer = _one(stmt) if stmt.type == "expression_statement" else stmt
    tokens = parts(outer)
    need(outer.type in {"assignment_statement", "assignment_expression", "assignment"}
         and len(tokens) == 3 and tokens[1].type == "=")
    if lang == "go":
        return _one(tokens[0]), _one(tokens[2])
    return tokens[0], tokens[2]


class Assignments:
    def __init__(self, lang, observer, inputs):
        self.lang, self.observer, self.inputs = lang, observer, inputs
        self.events, self.slots, self.locals = [], [], {}

    def start(self, names):
        need(self.observer not in names, "locally bound observer")
        self.params = names

    def condition(self, expr, depth=0):
        bound(depth <= 12)
        node = _unwrap(expr)
        tokens = parts(node)
        if len(tokens) == 2 and tokens[0].type == ("not" if self.lang == "python" else "!"):
            return "not", self.condition(tokens[1], depth+1)
        if len(tokens) == 3 and tokens[1].type in {"&&", "||", "and", "or"}:
            op = "and" if tokens[1].type in {"&&", "and"} else "or"
            return op, self.condition(tokens[0], depth+1), self.condition(tokens[2], depth+1)
        index, eq = _comparison(node, self.lang, self.params)
        return ("not", ("input", index)) if eq else ("input", index)

    def slot(self, name):
        key = identifier(name, self.lang)
        need(key in self.locals, "unresolved local binding")
        return self.locals[key]

    def operand(self, expr, pointer=None):
        node = _unwrap(expr)
        info = dict(at=position(node))
        if node.type == "identifier":
            key = identifier(node, self.lang)
            if key in self.params:
                need(not pointer and (pointer is None or self.inputs == "zero"))
                return dict(info, op="parameter", index=self.params.index(key))
            slot = self.slot(node)
            need(pointer is None or self.slots[slot]["pointer"] == pointer)
            return dict(info, op="read", slot=slot)
        if pointer:
            if node.text == b"0" or self.lang == "cpp" and node.text == b"nullptr":
                return dict(info, op="null")
            tokens = parts(node)
            need(node.type == "pointer_expression" and len(tokens) == 2 and tokens[0].type == "&")
            slot = self.slot(_unwrap(tokens[1]))
            need(not self.slots[slot]["pointer"])
            return dict(info, op="address", slot=slot)
        request(node)
        return dict(info, op="constant")

    def declare(self, key, target, pointer, fixed, guard):
        need(key not in self.locals and (not guard or self.lang == "python"), "shadowed or block-scoped local")
        bound(len(self.slots) < 32)
        self.locals[key] = len(self.slots)
        self.slots.append(dict(at=position(target), pointer=pointer, fixed=fixed))

    def add(self, stmt, guard):
        decl = _declaration(stmt, self.lang)
        if decl is None:
            target, value = _assignment(stmt, self.lang)
        else:
            target, value, pointer, fixed = decl
        key = identifier(target, self.lang)
        need(key not in self.params and key != self.observer, "input or observer written")
        if decl is not None:
            self.declare(key, target, pointer, fixed, guard)
        elif self.lang == "python" and key not in self.locals:
            self.declare(key, target, False, False, guard)
        slot = self.slot(target)
        rhs = self.operand(value, self.slots[slot]["pointer"]) if value else None
        self.events.append(dict(slot=slot, declaration=decl is not None, guard=list(guard),
                                at=position(stmt), target=position(target), value=rhs))
