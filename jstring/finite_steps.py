"""Bounded walk to one Java assertion in a parsed, well-typed void method.

prepare(body, target, validate) checks the entire block. validate(role, node)
must reject unsupported expressions, bindings and effects by raising. For
'case' return the constant int. Other roles are 'condition', 'selector'
(expression nodes), 'statement' (local declaration or bare assignment/update)
and 'assert' (full assertion, including the target).

plan.run(visit) takes a fresh private callback per input. Return None for
statements, exact int for selectors and bool for conditions and earlier
assertions (False aborts). By default stop when the target is first reached.
An optional observer can instead handle every visit. Discard callback state
on any exception. No Java code is loaded or executed.
"""
from dataclasses import dataclass

from .decision_errors import Exhausted
from .guard_values import expect
from .model import children


def _integer(value):
    expect(type(value) is int and -(2**31) <= value < 2**31, "expected Java int")
    return value


@dataclass(frozen=True)
class _Plan:
    root: object

    def run(self, visit, *, target_visit=None, jump=None):
        remaining = 512

        def walk(step):
            nonlocal remaining
            remaining -= 1
            if remaining < 0:
                raise Exhausted("Java step limit exceeded")
            role, *args = step
            if role == "block":
                for child in args:
                    if result := walk(child):
                        return result
            elif role == "if":
                return walk(args[1] if walk(args[0]) else args[2])
            elif role == "loop":
                init, condition, body, update = args
                walk(init)
                count = 0
                while walk(condition):
                    if count == 8:
                        raise Exhausted("Java iteration limit exceeded")
                    count += 1
                    result = walk(body)
                    if result == "break":
                        break
                    if result and result != "continue":
                        return result
                    walk(update)
            elif role == "switch":
                selector, labels, groups = args
                start = labels.get(walk(selector), labels.get(None, len(groups)))
                for group in groups[start:]:
                    result = walk(group)
                    if result == "break":
                        break
                    if result:
                        return result
            elif role == "reached":
                if target_visit is None:
                    return role
                passed = target_visit()
                expect(type(passed) is bool, "expected Java assertion result")
                return None if passed else "aborted"
            elif role in {"return", "break", "continue"}:
                if jump is not None:
                    jump(role, args[0])
                return role
            elif role == "do":
                body, condition = args
                for _ in range(8):
                    result = walk(body)
                    if result == "break":
                        break
                    if result and result != "continue":
                        return result
                    if not walk(condition):
                        break
                else:
                    raise Exhausted("Java iteration limit exceeded")
            elif role == "always":
                return True
            else:
                value = visit(role, args[0])
                if role == "selector":
                    return _integer(value)
                if role == "statement":
                    expect(value is None, "ambiguous Java write")
                else:
                    expect(type(value) is bool, "expected Java boolean")
                    if role == "condition":
                        return value
                    if not value:
                        return "aborted"
            return None

        try:
            return walk(self.root) or "bypass"
        finally:
            # Do not leave every recursive walk holding its callbacks and
            # analysis until a later cyclic collection.
            del walk


def prepare(body, target, validate, *, extended=False):
    """Build a reusable plan. A break exits the nearest loop or switch.

    extended=True permits do-while and unlabeled continue to the nearest
    enclosing loop. The jump callback sees each executed continue once.
    """
    expect(body.type == "block" and not body.has_error, "expected Java block")
    if body.descendant_count > 4096 or body.end_byte - body.start_byte > 65536:
        raise Exhausted("Java block limit exceeded")
    expect(b"\\u" not in body.text, "unsupported Java Unicode escape")
    found = False
    empty = ("block",)
    error = "unsupported Java control flow"

    def checked(role, node):
        expect(node is not None, error)
        validate(role, node)
        return role, node

    def write(node):
        if node is None:
            return empty
        expect(node.type in {"local_variable_declaration", "assignment_expression",
                             "update_expression"}, error)
        return checked("statement", node)

    def build(node, depth=0, context=None):
        nonlocal found
        if depth > 32:
            raise Exhausted("Java control nesting limit exceeded")

        def child(item):
            return build(item, depth + 1, context)

        kind = node.type
        items = children(node)
        field = node.child_by_field_name
        if kind == "block":
            return ("block", *map(child, items))
        if kind == ";":
            return empty
        if kind == "local_variable_declaration":
            return write(node)
        if kind == "expression_statement":
            expect(len(items) == 1, error)
            return write(items[0])
        if kind == "assert_statement":
            # validate must check both the guard and any optional detail.
            expect(len(items) in (1, 2), error)
            step = checked("assert", node)
            if node == target:
                found = True
                return ("reached",)
            return step
        if extended is True and kind == "continue_statement":
            expect(not items and context == "loop", error)
            return "continue", node
        if kind in {"break_statement", "return_statement"}:
            expect(not items and (context is not None or kind == "return_statement"), error)
            return kind.split("_")[0], node
        if kind == "if_statement":
            alternative = field("alternative")
            return ("if", checked("condition", field("condition")),
                    child(field("consequence")), child(alternative) if alternative else empty)
        if extended is True and kind == "do_statement":
            loop_body = build(field("body"), depth + 1, "loop")
            return "do", loop_body, checked("condition", field("condition"))
        if kind in {"for_statement", "while_statement"}:
            expect(all(len(node.children_by_field_name(k)) <= 1 for k in ("init", "update")), error)
            init = write(field("init"))
            test = field("condition")
            condition = checked("condition", test) if test else ("always",)
            update = write(field("update"))
            return "loop", init, condition, build(field("body"), depth + 1, "loop"), update
        expect(kind == "switch_expression", error)
        selector = checked("selector", field("condition"))
        labels, groups = {}, []
        for group in children(field("body")):
            expect(group.type == "switch_block_statement_group", error)
            label, *statements = children(group)
            expect(label.type == "switch_label", error)
            values = children(label)
            if label.children[0].type == "default":
                expect(not values, error)
                key = None
            else:
                expect(len(values) == 1, error)
                key = _integer(validate("case", values[0]))
            expect(key not in labels, "duplicate Java switch label")
            labels[key] = len(groups)
            groups.append(("block", *(build(s, depth + 1, context or "switch") for s in statements)))
        return "switch", selector, labels, groups

    try:
        plan = _Plan(build(body))
    finally:
        del build
    expect(found, "target must be a complete Java assertion in this block")
    return plan
