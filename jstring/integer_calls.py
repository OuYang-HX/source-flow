"""Fixed-arity Java invocation for a closed integral overload set.

Only declared operand types enter dispatch. The same small value can come
from a byte, char, int or long. Constant narrowing at assignment sites does
not apply to invocation arguments (JLS 5.3, 15.12.2).
"""
from __future__ import annotations

from .conversions import _JAVA, _literal
from .direct_calls import Unresolved, _require, arguments
from .model import children
from .predicates import JAVA_STORAGE, parts
from .typed_calls import TypedCalls

_TO = {"byte": {"byte", "short", "int", "long"}, "short": {"short", "int", "long"},
       "char": {"char", "int", "long"}, "int": {"int", "long"}, "long": {"long"},
       "boolean": {"boolean"}}
_PRIMITIVES = {k: (v if k == "boolean" else v | {"float", "double"}) for k,v in _TO.items()}
_PRIMITIVES.update({"float":{"float","double"}, "double":{"double"}})


def _assigned_read(query, owner, name):
    """A blank local can be assigned by several branches before use."""
    from .partition import _instructions
    from .reaching import Reaching

    unit_for = query.owner._unit_for
    _require(unit_for and owner.descendant_count<=4096, "unproved read before write")
    unit = unit_for(owner,"java")
    # The ordinary declaration IR excludes writes embedded in arguments.
    # Use the exact same lowering as the integer call interpreter.
    if "_argument_reads" not in unit.__dict__:
        graph = Reaching(_instructions(unit))
        proven,missing = set(),set()
        if not graph.reasons:
            for use,n in zip(graph.uses,graph.use_nodes,strict=True):
                (missing if use["mayBeUnassigned"] else proven).add(n)
        unit._argument_reads = proven-missing
    _require(name in unit._argument_reads, "unproved read before write")


def _checked_write(query, file, node, left, token, depth):
    """Validate writes used as arguments before relying on their declared type."""
    from .integer_constants import integral
    from .structure import enclosing
    from .symbols import _modifiers

    owner = enclosing(left)
    bindings = query.owner._locals(owner,"java")
    slot = bindings.declaration(left)
    _require(slot and not bindings.issues, "uncertain local write")
    scope = slot.parent
    items = parts(node)
    plain = node.type=="assignment_expression" and len(items)==3 and items[1].type=="="
    if scope.type=="variable_declarator":
        value = scope.child_by_field_name("value")
        if not plain and not (value and value.end_byte<=node.start_byte):
            _assigned_read(query,owner,left)
        scope = scope.parent
    _require(scope and scope.type in {"local_variable_declaration","formal_parameter"} and
             scope.child_count<=32 and "final" not in _modifiers(scope), "expected a writable primitive")
    if node.type=="update_expression":
        return token
    _require(len(items)==3,"invalid assignment")
    right = items[2]
    declared = _argument(query,file,right,depth+1,updates=True)
    if plain:
        if token not in _PRIMITIVES.get(declared,()):
            _require(token in {"byte","short","char"} and declared in {"byte","short","char","int"},
                     "unsupported assignment conversion")
            known = integral(query,right,depth+1)
            _require(known and known[0]==declared and _JAVA[token].lower<=known[1]<=_JAVA[token].upper,
                     "no representable assignment constant")
    elif items[1].type in {"&=","|=","^=","<<=",">>=",">>>="}:
        _require(declared in _JAVA,"expected an integral update operand")
    else:
        _require(items[1].type in {"+=","-=","*=","/=","%="} and declared in _JAVA,
                 "unsupported compound assignment")
    return token


def _argument(query, file, node, depth=0, *, updates=False):
    kind = node.type
    _require(node.child_count <= 32 and node.end_byte-node.start_byte <= 4096,
             "large Java invocation argument")
    query._step(depth)
    primitive = getattr(query,"primitive_operands",False)
    if primitive and kind in {"decimal_floating_point_literal","hex_floating_point_literal"}:
        from .java_literals import floating
        return floating(node)[0]
    if primitive and kind=="character_literal":
        from .java_literals import character
        character(node)
        return "char"
    if updates and kind in {"assignment_expression", "update_expression"}:
        from .integer_writes import target
        left = target(node)
        _require(left and left.type == "identifier", "expected local integer target")
        token = query.expr(file, left, depth+1).token
        _require(token in JAVA_STORAGE, "expected integral target")
        if primitive:
            return _checked_write(query,file,node,left,token,depth)
        return token
    if kind == "cast_expression":
        hint = node.child_by_field_name("type")
        if (hint and hint.type in {"integral_type", "floating_point_type", "boolean_type"}
                and primitive):
            value = node.child_by_field_name("value")
            _require(value, "expected cast operand")
            operand = _argument(query, file, value, depth+1, updates=updates)
            _require(operand in _PRIMITIVES and (operand == "boolean") == (hint.type == "boolean_type"),
                     "unsupported primitive cast")
            return query.declared(file, hint, depth+1).token
        _require(hint and hint.type == "integral_type", "unsupported cast")
        return query.declared(file, hint, depth+1).token
    if kind == "parenthesized_expression":
        items = children(node)
        _require(len(items) == 1, "expected a single parenthesized argument")
        return _argument(query, file, items[0], depth+1, updates=updates)
    if kind == "unary_expression":
        items = parts(node)
        if len(items) == 2 and items[0].type == "!" and primitive:
            _require(_argument(query, file, items[1], depth+1, updates=updates) == "boolean",
                     "expected a boolean operand")
            return "boolean"
        _require(len(items) == 2 and items[0].type in {"+", "-", "~"}, "unsupported unary operator")
        if items[0].type == "-" and items[1].type == "decimal_integer_literal":
            try:
                return _literal("java", items[1], True).typ.name
            except ValueError:
                raise Unresolved("out of range unary argument") from None
        operand = _argument(query, file, items[1], depth+1, updates=updates)
        if (operand in {"float","double"} and items[0].type != "~"
                and primitive):
            return operand
        _require(operand in JAVA_STORAGE, "not an integral operand")
        return "long" if operand == "long" else "int"
    if kind == "binary_expression":
        items = parts(node)
        _require(len(items) == 3, "unsupported Java binary expression")
        op = items[1].type
        a, b = (_argument(query, file, n, depth+1, updates=updates) for n in (items[0], items[2]))
        if a == b == "boolean" and primitive:
            _require(op in {"&&", "||", "&", "|", "^", "==", "!="}, "unsupported boolean operation")
            return "boolean"
        if ({a,b} & {"float","double"}) and primitive:
            _require(all(t in _PRIMITIVES and t != "boolean" for t in (a,b)), "expected numeric operands")
            if op in {"==", "!=", "<", "<=", ">", ">="}:
                return "boolean"
            _require(op in {"+", "-", "*", "/", "%"}, "unsupported floating operator")
            return "double" if "double" in (a,b) else "float"
        _require(a in JAVA_STORAGE and b in JAVA_STORAGE, "not an integral pair")
        if op in {"==", "!=", "<", "<=", ">", ">="}:
            return "boolean"
        if op in {"<<", ">>", ">>>"}:
            return "long" if a == "long" else "int"
        _require(op in {"+", "-", "*", "/", "%", "&", "|", "^"}, "unsupported operator")
        return "long" if "long" in (a, b) else "int"
    return query.expr(file, node, depth+1).token


def _fits(src, dst, conversions=_TO):
    return all(b in conversions.get(a, ()) for a, b in zip(src, dst, strict=True))


class IntegerCalls(TypedCalls):
    updates = False
    conversions = _TO
    declaration_kinds = {"integral_type", "boolean_type"}

    def _select(self, file, node, query, source, choices):
        _require(0 < len(choices) <= 32, "unresolved or excessive Java overloads")
        actual = arguments(node, "java")
        _require(len(actual) <= 16, "excessive Java invocation arity")
        # Validate all signatures before ruling out arity. Keep the existing
        # exact resolver for any group outside this narrow conversion model.
        declared = [(m, self._signature(source, m)) for m in choices]
        signatures = []
        references = False
        for method, params in declared:
            if len(params) != len(actual):
                continue
            types = []
            for param in params:
                decl = param.parent
                _require(not decl.child_by_field_name("dimensions"), "unsupported array parameter")
                hint = decl.child_by_field_name("type")
                if (self.require_applicability and hint and hint.type in {"type_identifier","scoped_type_identifier"}
                        and not method.child_by_field_name("type_parameters")):
                    # A primitive argument cannot be boxed during strict
                    # invocation. Retain this signature for exact lookup
                    # whenever a supplied type can itself be a reference.
                    references = True
                    types.append(None)
                    continue
                if not hint or hint.type not in self.declaration_kinds:
                    return super()._select(file, node, query, source, choices)
                types.append(query.declared(source, hint).token)
            signatures.append((method, tuple(types)))
        _require(signatures, "argument count mismatch")
        supplied = tuple(_argument(query, file, n, updates=self.updates) for n in actual)
        if references and any(token not in self.conversions for token in supplied):
            return super()._select(file, node, query, source, choices)
        possible = [(m, t) for m, t in signatures if _fits(supplied, t, self.conversions)]
        winners = [m for m, t in possible if all(_fits(t, other, self.conversions) for _, other in possible)]
        _require(len(winners) == 1, "no unique most specific integral overload")
        return winners[0]
