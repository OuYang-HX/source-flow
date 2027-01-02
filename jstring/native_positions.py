"""Read symbolic array positions. Every pointer move is checked in evaluation order."""
from . import sequence_native as syntax
from .assignment_syntax import Assignments
from .decision_errors import Exhausted, Unsupported
from .handle_guards import _unwrap
from .native_sharing import Prefix as Bindings, _number_at
from .storage_trace import Storage, _index
from .structure import position


def need(ok, why="expected a position in a fixed local array"):
    if not ok:
        raise Unsupported(why)


def _integer(n):
    need(type(n) is int and -32767 <= n <= 32767, "unsupported element displacement")
    return n


def _shift(ref, delta):
    need(type(ref) is dict)
    return dict(slot=ref["slot"], moves=[*ref["moves"], _integer(delta)])


def _index_parts(node, lang):
    if lang == "cpp":
        base, indices = syntax._parts(node, "subscript_expression", None, "subscript_argument_list")
        _, index, _ = syntax._parts(indices, "subscript_argument_list", "[", None, "]")
    else:
        base, _, index, _ = syntax._parts(node, "subscript_expression", None, "[", None, "]")
    return base, index


class Positions(Bindings):
    """A term is one scalar displacement or a local binding plus ordered moves."""

    def term(self, expr, depth=0):
        if depth > 16:
            raise Exhausted("position arithmetic nesting limit exceeded")
        node = _unwrap(expr)
        def sub(child):
            return self.term(child, depth + 1)

        if node.type == "identifier":
            return dict(slot=self.ref(node)["slot"], moves=[])
        if node.type == "number_literal":
            return _number_at(self.lang, node)
        if node.type == "unary_expression":
            op, child = syntax._parts(node, "unary_expression", None, None)
            need(op.type in ("+", "-"))
            value = _integer(sub(child))
            return value if op.type == "+" else -value
        if node.type == "pointer_expression":
            _, element = syntax._parts(node, "pointer_expression", "&", None)
            base, index = _index_parts(_unwrap(element), self.lang)
            return _shift(sub(base), sub(index))
        left, op, right = syntax._parts(node, "binary_expression", None, None, None)
        need(op.type in ("+", "-", "*"))
        a, b = sub(left), sub(right)
        if type(a) is int and type(b) is int:
            return _integer(a * b if op.type == "*" else a + b if op.type == "+" else a - b)
        if op.type == "+" and type(a) is int:
            a, b = b, a
        need(op.type != "*" and type(b) is int)
        return _shift(a, b if op.type == "+" else -b)

    def pointer(self, node):
        value = self.term(node)
        need(type(value) is dict)
        return value


class PositionProgram(Assignments):
    def __init__(self, lang, observer, mode):
        super().__init__(lang, observer, mode)
        self.bindings = Positions(lang)

    def condition(self, expr, depth=0):
        node = _unwrap(expr)
        if node.type == "identifier":
            need(node.text in self.params, "expected an unmodified scalar input")
            return "input", self.params.index(node.text)
        return super().condition(node, depth)

    def add(self, stmt, guard):
        step = self.bindings.step(stmt)
        need(not self.bindings.ids.keys() & set(self.params), "parameter redeclaration")
        self.events.append(dict(at=position(stmt), guard=list(guard), step=step))

    def argument(self, node, subtract):
        if subtract:
            a, _, b = syntax._parts(_unwrap(node), "binary_expression", None, "-", None)
            return dict(at=position(node), operands=[
                dict(at=position(side), value=self.bindings.pointer(side)) for side in (a, b)])
        return dict(at=position(node), value=self.bindings.term(node))


class PositionStore(Storage):
    def address(self, operand):
        # A write from the base Storage class must stay strictly inside the array.
        if type(operand) is dict and operand.keys() == {"slot", "offset"}:
            return super().address(operand)
        need(type(operand) is dict and operand.keys() == {"slot", "moves"})
        slot = _index(operand["slot"], len(self.bindings))
        obj, offset = self.bindings[slot]
        size = len(self.objects[obj]["slots"])
        moves = operand["moves"]
        need(type(moves) is list and len(moves) <= 16)
        for move in moves:
            offset += _integer(move)
            need(0 <= offset <= size, "position outside array or its one-past endpoint")
        return obj, offset

    def apply(self, step):
        if step["op"] in ("rebind", "bind"):
            need(type(step["from"]) is dict and "moves" in step["from"])
        self.step(step)

    def ref_value(self, ref):
        need(type(ref) is dict and "moves" in ref)
        return self.address(ref)

    def argument(self, arg):
        value = arg["value"]
        if type(value) is int:
            _integer(value)
            return None
        return self.ref_value(value)
