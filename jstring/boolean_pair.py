"""Compare two complete Boolean selections on one shared input domain."""
from .boolean_domain import _domain, _evaluate, _witness
from .boolean_outcomes import _Derived, bind
from .decision_errors import ExpectedIssue, InvalidInput, Reason, Unsupported, strict_decisions
from .decisions import Request, _resolve, _validate
from .inspection import Inspector
from .structure import enclosing


def _selection(pair, bound, contract):
    if type(pair) is not tuple or len(pair) != 2:
        raise InvalidInput("expected an inspector and request")
    view, item = pair
    if not isinstance(view, Inspector) or not isinstance(item, Request):
        raise InvalidInput("expected an inspector and request")
    if item.contract is not None and bind(item.contract) != bound:
        raise InvalidInput("conflicting Boolean contracts")
    _validate(Request(item.file, item.start, item.end, item.fact, contract), {"boolean_outcomes"})
    ev = view.evaluator
    node = _resolve(ev, item)
    unit = view._unit(enclosing(node), ev.language_of(item.file))
    derived = isinstance(bound, _Derived)
    if unit.lang == "sql":
        from .boolean_sql import extract
        if derived:
            raise Unsupported("expected named columns")
        tree, _, _ = extract(view._ensure_flow(), item.file, node, unit, bound[0])
        return tree, tuple(range(len(bound[0])))

    from .boolean_expression import extract
    if not derived and any(bound[1]):
        raise Unsupported("nullable inputs require SQL")
    tree, declarations, _ = extract(view._ensure_flow(), item.file, node, unit, None)
    if derived:
        return tree, tuple(range(len(declarations)))
    # The syntax tree indexes declarations. Permute its input bit sets once.
    indices = {name.encode(): i for i, name in enumerate(bound[0])}
    if {decl.text for decl in declarations} != indices.keys():
        raise Unsupported("parameter mismatch")
    return tree, tuple(indices[decl.text] for decl in declarations)


def _unknown(reason, side):
    return dict(complete=False, reason=reason.value, side=side, verdict="unknown",
                rows=None, same=None, different=None, whereChanged=None, first=None)


def compare(before, after, *, contract) -> dict:
    """Compare (Inspector, Request) pairs without exposing either snapshot."""
    side = "contract"
    with strict_decisions():
        try:
            bound = bind(contract)
            derived = isinstance(bound, _Derived)
            if derived and bound.order != "parameters":
                raise InvalidInput("column order must be explicit")
            side = "before"
            left, a = _selection(before, bound, contract)
            side = "after"
            right, b = _selection(after, bound, contract)
            side = "pair"
            if len(a) != len(b):
                raise Unsupported("different arity")
            nullable = (False,) * len(a) if derived else bound[1]
            radices, strides, columns, full = _domain(nullable)
            side = "before"
            old = _evaluate(left, tuple(columns[i] for i in a), full)
            side = "after"
            new = _evaluate(right, tuple(columns[i] for i in b), full)
        except ExpectedIssue as exc:
            return _unknown(exc.reason, side)
        except RecursionError:
            return _unknown(Reason.EXHAUSTED, side)

    return _comparison(old, new, radices, strides, full.bit_length())


def _comparison(old, new, radices, strides, rows):
    passed = old.yes ^ new.yes
    changed = passed | (old.no ^ new.no)
    first = None
    if changed:
        bit = changed & -changed

        def value(result):
            return True if result.yes & bit else False if result.no & bit else None

        first = dict(inputs=_witness(changed, strides, radices), before=value(old), after=value(new))
    different = changed.bit_count()
    return dict(complete=True, reason=Reason.SOLVED.value, side=None,
                verdict="different" if changed else "equal", rows=rows, same=rows - different,
                different=different, whereChanged=passed.bit_count(), first=first)
