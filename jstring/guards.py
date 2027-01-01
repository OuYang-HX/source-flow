"""A finite Boolean input domain for acyclic, local conditions.

A bit denotes one complete Boolean valuation. Expression alternatives carry
the bits that witness them. Intersecting these masks at each operator keeps
repeated reads correlated even after assignments and short-circuit tests.
No source expression is compiled, evaluated by a language runtime or imported.
"""
from __future__ import annotations

from fractions import Fraction

from .direct_calls import parameters
from .guard_values import (DYNAMIC as _DYNAMIC, Collection, UNDEFINED, boolean, bounded as _bounded,
                           expect as _expect, js_type, operation as _operation, to_number)
from .predicates import c_bool_context, declared, parts
from .scalar import _JS, _NUMBER, scalar
from .structure import position

_MAX_PARAMS = 8
_MAX_DEPTH = 32
_MAX_STEPS = 32_768
_MAX_BLOCKS = 128
_MAX_EVIDENCE = 96
_BINARY = {"binary_expression", "binary_operator", "comparison_operator", "boolean_operator"}
_UNARY = {"not_operator", "unary_expression", "unary_operator"}
_AND = {"&&", "and"}
_OR = {"||", "or"}
_WRAPS = {"parenthesized_expression", "condition_clause", "non_null_expression", "expression_list"}


def _strip(node):
    for _ in range(_MAX_DEPTH):
        if node.type not in _WRAPS or node.child_count > 12:
            break
        values = [c for c in node.named_children if not c.is_extra]
        if len(values) != 1 or any(c.type == "," for c in node.children):
            break
        node = values[0]
    return node


def _merge(dst, group):
    for key, mask in group.items():
        dst[key] = dst.get(key, 0) | mask
    return dst


def _constant(x, mask):
    # Python aliases True to 1 and False to 0 in a dictionary. Keep both
    # the underlying sort and value for languages with distinct Boolean types.
    return {(type(x), x): mask} if mask else {}


def _partition(group, lang):
    yes = no = 0
    for (_, value), bits in group.items():
        if boolean(value, lang):
            yes |= bits
        else:
            no |= bits
    return yes, no


def _hoisted(slot):
    return (slot.parent.type == "variable_declarator"
            and slot.parent.parent.type == "variable_declaration")


class _Paths:
    def __init__(self, file, unit, flow):
        self.file, self.unit, self.flow = file, unit, flow
        self.ir, self.lang = unit.ir, unit.lang
        self.remaining = _MAX_STEPS
        self.literals, self.slots, self.hints = {}, {}, {}
        self.proof = {}
        self.assumptions = []
        self.c_bool = None
        self.worlds = None
        self.script = self.lang in _DYNAMIC and unit.node.type in {"program", "module"}
        self.undeclared = None

    def spend(self, amount=1):
        self.remaining -= amount
        _expect(self.remaining >= 0, "finite condition work limit exceeded")

    def note(self, role, node):
        key = role, node
        if key not in self.proof:
            _expect(len(self.proof) < _MAX_EVIDENCE, "condition evidence limit exceeded")
            self.proof[key] = dict(file=self.file, role=role, **position(node))

    def signature(self):
        lang, ir = self.lang, self.ir
        _expect(lang in _DYNAMIC | {"java", "go", "rust", "c", "cpp"},
                "unsupported finite condition language")
        _expect(not ir.reasons, "incomplete local instructions")
        _expect(len(ir.code) <= _MAX_BLOCKS and len(ir.slots) <= 64,
                "finite condition unit limit exceeded")
        _expect(all(b["kind"] in {"entry", "exit", "statement", "branch", "return"}
                    for b in ir.blocks), "unsupported condition control flow")
        _expect(self.flow.primitive_context(self.file, lang), "ambiguous primitive declarations")
        if lang in {"c", "cpp"}:
            root = self.flow.ev.root_of(self.file)
            plain = c_bool_context(root)
            _expect("true" in plain and "false" in plain, "uncertain preprocessor context")
            self.c_bool = plain.__contains__
        formals = () if self.script else parameters(self.unit.node, lang)
        _expect(len(formals) <= _MAX_PARAMS and set(formals) == set(ir.params),
                "expected at most eight plain parameters")
        self.worlds = 1 << len(formals)
        all_rows = (1 << self.worlds) - 1
        env = {}
        if lang in _DYNAMIC and formals:
            self.assumptions.append("all actual arguments are primitive Booleans")
        for index, slot in enumerate(formals):
            self.note("Boolean parameter", slot)
            hint = slot.parent.child_by_field_name("type")
            if lang in _DYNAMIC:
                if hint:
                    _expect(hint.end_byte - hint.start_byte <= 32 and
                            hint.text.strip().lstrip(b":").strip() in {b"bool", b"boolean"},
                            "non-Boolean parameter annotation")
            else:
                _expect(declared(slot, lang, c_bool=self.c_bool) == "boolean",
                        "expected a Boolean parameter")
            mask = sum(1 << j for j in range(self.worlds) if j & (1 << index))
            env[slot] = _merge(_constant(True, mask), _constant(False, all_rows ^ mask))
        if lang in _JS and not self.script:
            for slot in ir.slots:
                if slot not in env and _hoisted(slot):
                    env[slot] = _constant(UNDEFINED, all_rows)
        return all_rows, env

    def undefined(self):
        # ECMAScript permits a binding named undefined. Its grammar can
        # spell an occurrence as a special node even in a shadowing scope.
        if self.undeclared is None:
            root = self.flow.ev.root_of(self.file)
            _expect(root and root.descendant_count <= 4096 and root.end_byte <= 131072,
                    "undefined binding check limit exceeded")
            pending = [root]
            while pending:
                n = pending.pop()
                self.spend()
                if n.type in {"identifier", "shorthand_property_identifier_pattern", "undefined"}:
                    _expect(n.end_byte - n.start_byte <= 256 and b"\\" not in n.text,
                            "uncertain identifier spelling")
                    if n.text == b"undefined":
                        _expect(n.type == "undefined" and n.parent.type in _BINARY | _UNARY | _WRAPS,
                                "possible local undefined binding")
                _expect(n.type not in {"with_statement", "import_statement", "call_expression"},
                        "uncertain undefined binding scope")
                pending.extend(n.named_children)
            self.undeclared = True
            # A source snapshot has no authority over a host's global
            # environment. Keep the conditional answer visible in review.
            self.assumptions.append("standard ECMAScript global environment")
        return UNDEFINED

    def collection(self, node, env, active, depth):
        # Only ordinary direct elements. In particular, a spread may change
        # the length and a computed key could execute an expression.
        elements = [c for c in node.named_children if not c.is_extra]
        for child in elements:
            value = child
            if node.type in {"dictionary", "object"}:
                _expect(child.type == "pair" and child.child_count <= 8, "uncertain collection entry")
                key = child.child_by_field_name("key")
                _expect(key and key.type in {"property_identifier", "string", "integer", "number"},
                        "uncertain collection key")
                # Python string keys can contain evaluated interpolation.
                # Syntax alone does not prove a dictionary literal completes.
                if self.lang == "python":
                    self.evaluate(key, env, active, depth + 1)
                value = child.child_by_field_name("value")
            self.evaluate(value, env, active, depth + 1)
        return _constant(Collection.NONEMPTY if elements else Collection.EMPTY, active)

    def evaluate(self, node, env, active, depth=0):
        if not active:
            return {}
        self.spend()
        _expect(depth <= _MAX_DEPTH and node is not None and node.child_count <= 16,
                "finite condition expression limit exceeded")
        node = _strip(node)
        kind = node.type
        if self.lang in _DYNAMIC:
            if kind == "undefined" and self.lang in _JS:
                return _constant(self.undefined(), active)
            if kind in {"array", "object", "list", "tuple", "dictionary"}:
                return self.collection(node, env, active, depth)
        if kind == "identifier":
            if node not in self.slots:
                self.slots[node] = self.ir.bindings.declaration(node)
            values = env.get(self.slots[node])
            _expect(values, "missing local definition")
            self.spend(len(values))
            selected = {k: rows & active for k, rows in values.items() if rows & active}
            _expect(sum(selected.values()) == active, "incomplete local definition")
            return selected
        if (kind in _NUMBER or kind in {"true", "false", "boolean_literal"}
                or self.lang in _DYNAMIC and kind in {"null", "none", "string"}):
            if node not in self.literals:
                token = scalar(node, self.lang, c_bool=self.c_bool)
                numeric = self.lang in _DYNAMIC and token.get("kind") == "float"
                _expect(token["complete"] and (token["kind"] in {"integer", "boolean", "null", "string"}
                                               or numeric),
                        "unsupported condition literal")
                value = Fraction(token["value"]) if numeric else token["value"]
                self.literals[node] = _bounded(value, self.lang)
            return _constant(self.literals[node], active)
        if kind in _UNARY:
            pieces = parts(node)
            _expect(len(pieces) == 2, "ambiguous unary expression")
            op, body = pieces
            values = self.evaluate(body, env, active, depth + 1)
            if self.lang in _JS and op.type == "void":
                return _constant(UNDEFINED, active)
            if self.lang in _JS and op.type == "typeof":
                result = {}
                for (_, value), bits in values.items():
                    _merge(result, _constant(js_type(value), bits))
                return result
            if op.type in {"not", "!"}:
                t, f = _partition(values, self.lang)
                return _merge(_constant(True, f), _constant(False, t))
            _expect(op.type in {"+", "-"}, "unsupported unary condition operator")
            result = {}
            for (_, x), m in values.items():
                number = to_number(x, self.lang)
                value = _bounded(number if op.type == "+" else -number, self.lang)
                _merge(result, _constant(value, m))
            return result
        if kind in {"conditional_expression", "ternary_expression"}:
            condition = node.child_by_field_name("condition")
            yes, no = node.child_by_field_name("consequence"), node.child_by_field_name("alternative")
            if self.lang == "python" and node.named_child_count == 3:
                yes, condition, no = node.named_children
            _expect(condition and yes and no, "unsupported conditional expression")
            if self.lang in {"java", "c", "cpp"}:
                # Both arms determine the common type, including an unselected
                # floating or unsigned operand. Only accept proven leaves.
                for arm in (yes, no):
                    _expect(_strip(arm).type in _NUMBER | {"identifier", "true", "false"},
                            "unproven conditional operand type")
                    self.evaluate(arm, env, active, depth + 1)
            t, f = _partition(self.evaluate(condition, env, active, depth + 1), self.lang)
            return _merge(self.evaluate(yes, env, t, depth + 1), self.evaluate(no, env, f, depth + 1))
        _expect(kind in _BINARY, "unsupported condition operand")
        pieces = parts(node)
        if kind == "comparison_operator" and len(pieces) > 3 and self.lang == "python":
            # Python evaluates each middle operand once. Only valuations
            # that passed the previous comparison reach the next operand.
            _expect(len(pieces) % 2, "malformed comparison chain")
            previous = self.evaluate(pieces[0], env, active, depth + 1)
            remaining = active
            for i in range(1, len(pieces), 2):
                if not remaining:
                    break
                current = self.evaluate(pieces[i + 1], env, remaining, depth + 1)
                remaining, _ = _partition(self.combine(previous, pieces[i].type, current), self.lang)
                previous = current
            return _merge(_constant(True, remaining), _constant(False, active ^ remaining))
        _expect(len(pieces) == 3, "unsupported chained comparison")
        left, token, right = pieces
        op = token.type
        a = self.evaluate(left, env, active, depth + 1)
        if op == "??" and self.lang in _JS:
            result = {k: rows for k, rows in a.items() if k[1] is not None and k[1] is not UNDEFINED}
            return _merge(result, self.evaluate(right, env, active ^ sum(result.values()), depth + 1))
        if op in _AND | _OR:
            t, f = _partition(a, self.lang)
            take, skip = (t, f) if op in _AND else (f, t)
            b = self.evaluate(right, env, take, depth + 1)
            if self.lang in _DYNAMIC:
                # Short circuiting returns the selected operand in these languages.
                return _merge({k: mask & skip for k, mask in a.items() if mask & skip}, b)
            yes, no = _partition(b, self.lang)
            value = _merge(_constant(True, yes), _constant(False, no))
            return _merge(_constant(op in _OR, skip), value)
        b = self.evaluate(right, env, active, depth + 1)
        return self.combine(a, op, b)

    def combine(self, a, op, b):
        self.spend(len(a) * len(b))
        result = {}
        for (_, x), xmask in a.items():
            for (_, y), ymask in b.items():
                if both := xmask & ymask:
                    _merge(result, _constant(_operation(op, x, y, self.lang), both))
        return result

    def store(self, ins, env, active):
        a, slot = ins.action, ins.slot
        if a.kind == "expr" and not ins.conditional:
            # Pure expression statements include Go writes to the blank
            # identifier. Unsupported calls and mutations stop evaluation.
            self.evaluate(a.value, env, active)
            return
        _expect(a.kind in {"bind", "invalidate"} and slot is not None and not ins.conditional,
                "unsupported effect before condition")
        self.note("local write", ins.region)
        if (self.lang in _JS and slot.parent.type == "variable_declarator"
                and slot.parent.parent.type == "lexical_declaration"):
            token = slot.parent.parent.child_by_field_name("kind")
            _expect(token and token.type in {"const", "let"}, "unknown lexical binding")
            if a.target != slot:
                _expect(token.type != "const" and a.target.start_byte > slot.end_byte,
                        "write to an immutable or uninitialized binding")
            elif a.value is None:
                _expect(token.type == "let", "missing constant initializer")
                env[slot] = _constant(UNDEFINED, active)
                return
        if not a.compound and a.value is None:
            if self.lang not in _JS or not _hoisted(slot):
                env.pop(slot, None)
            return
        if a.compound:
            from .state_expressions import _operator
            op = _operator(a.target)
            _expect(op in {"++", "--", "+=", "-=", "*=", "%=", "/=", "//="},
                    "unsupported update before condition")
            left = self.evaluate(a.target, env, active)
            right = _constant(1, active) if op in {"++", "--"} else self.evaluate(a.value, env, active)
            values = self.combine(left, op[:-1], right)
        else:
            values = self.evaluate(a.value, env, active)
        if slot not in self.hints:
            self.hints[slot] = declared(slot, self.lang, c_bool=self.c_bool)
        hint = self.hints[slot]
        sorts = {t for t, _ in values}
        _expect(hint in {"infer", "dynamic"} or
                (hint == "boolean" and sorts == {bool}) or (hint == "integer" and sorts == {int}),
                "unproven local conversion")
        env[slot] = values

    def _branch(self, code, env, active):
        _expect(len(code) == 1 and code[0].action.kind == "test", "unexpected branch instruction")
        test = code[0].action.value
        self.note("condition", test)
        t, f = _partition(self.evaluate(test, env, active), self.lang)
        _expect((t | f) == active and not (t & f), "incomplete Boolean partition")
        return t, f

    def arrivals(self, target, universe, initial):
        """Partition inputs at the entry of one block. None means earlier exit."""
        for i, active, env in self.stops(target, universe, initial):
            if i != target and self.ir.blocks[i]["kind"] == "return":
                self.note("earlier exit", self.ir.nodes[i])
            yield active, env if i == target else None

    def stops(self, target, universe, initial):
        """Stop each path at the requested block or its first function exit."""
        ir = self.ir
        # Distinct path masks never overlap. A previously visited input bit
        # at the same statement would indicate a cycle, not a second path.
        visited = [0] * len(ir.code)
        todo = [(0, universe, initial)]
        while todo:
            i, active, env = todo.pop()
            self.spend()
            _expect(not visited[i] & active, "cyclic control dependency")
            visited[i] |= active
            kind = ir.blocks[i]["kind"]
            if i == target or kind in {"return", "exit"}:
                yield i, active, env
                continue
            code = ir.code[i]
            if kind == "branch":
                t, f = self._branch(code, env, active)
                destinations = {label: dest for dest, label in ir.succ[i]}
                _expect(len(ir.succ[i]) == 2 and destinations.keys() == {"true", "false"},
                        "ambiguous branch edges")
                if t:
                    self.spend(len(env) if f else 1)
                    todo.append((destinations["true"], t, dict(env) if f else env))
                if f:
                    todo.append((destinations["false"], f, env))
            else:
                _expect(kind in {"entry", "statement"} and len(ir.succ[i]) == 1
                        and ir.succ[i][0][1] == "next", "unsupported condition predecessor")
                for ins in code:
                    self.spend()
                    self.store(ins, env, active)
                todo.append((ir.succ[i][0][0], active, env))

    def solve(self, node):
        ir = self.ir
        universe, initial = self.signature()
        selected = _strip(node)
        matches = [i for i, code in enumerate(ir.code) for ins in code
                   if ins.action.kind == "test" and _strip(ins.action.value) == selected]
        _expect(len(matches) == 1, "expected one complete branch condition")
        target = matches[0]
        self.note("selected condition", node)
        yes = no = exited = 0
        for active, env in self.arrivals(target, universe, initial):
            if env is None:
                exited |= active
            else:
                _expect(ir.blocks[target]["kind"] == "branch", "unexpected branch location")
                t, f = self._branch(ir.code[target], env, active)
                yes |= t
                no |= f
        _expect(yes | no | exited == universe and not (yes & no or (yes | no) & exited),
                "incomplete finite input partition")
        counts = dict(true=yes.bit_count(), false=no.bit_count(), excluded=exited.bit_count())
        verdict = ("mixed" if yes and no else "always-true" if yes else
                   "always-false" if no else "unreachable")
        return verdict, counts


def describe(flow, file, node, unit):
    """Complete only for the stated primitive Boolean parameter domain."""
    paths = _Paths(file, unit, flow)
    data = dict(kind="finite-condition", domain="boolean-parameters", **position(node))
    try:
        verdict, counts = paths.solve(node)
        data.update(complete=True, reasons=[], verdict=verdict, counts=counts)
    except ValueError as exc:
        data.update(complete=False, reasons=[str(exc)], verdict="unknown")
    return dict(data, assumptions=paths.assumptions, evidence=list(paths.proof.values()),
                inputs=paths.worlds, steps=_MAX_STEPS - paths.remaining)
