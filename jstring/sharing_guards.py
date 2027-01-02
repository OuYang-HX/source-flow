"""Keep a caller's input class attached to its actual parameters through forwarding."""
from dataclasses import dataclass

from . import handle_guards, object_syntax
from .object_sharing import _bounded, _need
from .predicates import parts
from .structure import position


@dataclass(frozen=True, slots=True)
class Control:
    mode: str
    value: bool


def initialize(outer, inputs):
    params = outer.body["parameters"]
    row, mode = inputs["row"], inputs["mode"]
    _need(mode in ("zero-tests", "booleans") and 1 <= len(params) <= 4
          and type(row) is int and 0 <= row < 1 << len(params)
          and inputs["parameters"] == [outer.decls[i] for i in params])
    for i, slot in enumerate(params):
        outer.env[slot] = Control(mode, bool(row & (1 << i)))


def logic(frame, node, depth):
    """The operators are language-specific. Leaves still use binding-aware reads."""
    _bounded(depth <= 24)
    tokens = parts(node)
    if len(tokens) == 2 and tokens[0].type in ("!", "not"):
        return dict(op="logic", at=position(node), operator="not", left=frame.term(tokens[1], depth+1))
    if len(tokens) == 3:
        ops = {"&&":"and", "and":"and", "||":"or", "or":"or",
               "==":"eq", "===":"eq", "!=":"ne", "!==":"ne"}
        op = ops.get(tokens[1].type)
        if op:
            return dict(op="logic", at=position(node), operator=op,
                        left=frame.term(tokens[0], depth+1), right=frame.term(tokens[2], depth+1))
    return None


def statement(frame, row, nesting):
    frame.program.charge(frame.depth + nesting)
    if row.type == "return_statement":
        _need(len(frame.stack) > 1, "observation not reached")
        actions = object_syntax.statement(row, frame.lang)
        _need(len(actions) == 1 and actions[0].kind == "return")
        node = actions[0].value
        return dict(op="exit", at=position(row), value=frame.term(node, frame.depth+1) if node else None)

    def condition(expr):
        return frame.term(expr, frame.depth+1)

    decision = handle_guards.split(row, frame.lang, (), classify=condition, value_return=True)
    _need(decision)
    test, _, yes, no = decision
    return dict(op="branch", at=position(row), test=test, yes=frame.block(yes, nesting+1),
                no=frame.block(no, nesting+1))


def boolean(value):
    _need(isinstance(value, Control) and value.mode == "booleans", "expected a confirmed Boolean test")
    return value.value


def equal(vm, left, right):
    from .sharing_program import Ordinal
    if isinstance(left, Control) and isinstance(right, Control):
        return boolean(left) == boolean(right)
    if isinstance(left, Ordinal) and isinstance(right, Ordinal):
        vm.used.update(left.leaves | right.leaves)
        return left.value == right.value
    if isinstance(left, Ordinal):
        left, right = right, left
    _need(isinstance(left, Control) and left.mode == "zero-tests" and isinstance(right, Ordinal)
          and right.value == 0, "an integer class only determines a comparison with zero")
    vm.used.update(right.leaves)
    return not left.value


def evaluate(frame, op, depth):
    if op["op"] == "boolean":
        _need(type(op["value"]) is bool)
        return Control("booleans", op["value"])
    operator = op["operator"]
    left = frame.term(op["left"], depth+1)
    if operator == "not":
        value = not boolean(left)
    elif operator == "and":
        value = boolean(left) and boolean(frame.term(op["right"], depth+1))
    elif operator == "or":
        value = boolean(left) or boolean(frame.term(op["right"], depth+1))
    else:
        _need(operator in ("eq", "ne"))
        right = frame.term(op["right"], depth+1)
        value = equal(frame.vm, left, right) == (operator == "eq")
    return Control("booleans", value)


def choose(frame, step, depth, stop):
    _bounded(len(frame.vm.decisions) < 64)
    taken = boolean(frame.term(step["test"], depth+1))
    frame.vm.decisions.append(dict(frame=frame.number, at=step["at"], taken=taken))
    arm = step["yes"] if taken else step["no"]
    return frame.run(depth+1, stop, rows=arm)
