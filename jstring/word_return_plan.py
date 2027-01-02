"""Acyclic return choices after a simple prefix of initialized text locals."""
from .decision_errors import Exhausted, Unsupported
from .model import children
from .primitive_returns import _body, _hint
from .text_locals import initializers
from .ticket_returns import _one


def _need(ok):
    if not ok:
        raise Unsupported("expected complete text returns on both sides of a helper choice")


def _rows(body,lang):
    if body.type=="else_clause":
        body = _one(body)
    if body.type!="block" and body.type!="statement_block":
        return [body]
    return children(_one(body) if lang=="go" else body)


def plan(branch,target,lang):
    """Use the actual if/elif nodes as choice ids, including an early exit."""
    rows = _rows(target.unit.child_by_field_name("body"),lang)
    start = next((i for i,row in enumerate(rows) if row.type=="if_statement"),None)
    if start is None:
        return None
    prefix = initializers(target,lang,_hint,rows[:start])
    signatures = []
    remaining = 8

    def visit(body):
        nonlocal remaining
        _need(body)
        head = body[0]
        if head.type=="else_clause":
            _need(len(body)==1)
            return visit(_rows(head,lang))
        if head.type=="return_statement":
            _need(len(body)==1)
            value,params,result = _body(target,lang,head)
            signatures.append((params,result))
            return value
        _need(head.type in ("if_statement","elif_clause"))
        remaining -= 1
        if remaining<0:
            raise Exhausted("conditional return limit exceeded")
        condition = head.child_by_field_name("condition")
        yes = head.child_by_field_name("consequence")
        alternatives = head.children_by_field_name("alternative")
        _need(condition and yes and children(head)==[condition,yes,*alternatives])
        a = visit(_rows(yes,lang))
        if alternatives:
            if lang=="python":
                b = visit([*alternatives,*body[1:]])
            else:
                _need(len(body)==1)
                b = visit(_rows(_one_alt(alternatives),lang))
        else:
            b = visit(body[1:])
        form = "if" if b.end_byte<=head.end_byte else "early"
        branch.returns[head] = condition,a,b,form
        return head

    root = visit(rows[start:])
    hints,result = signatures[0]
    return root,hints,result,prefix


def _one_alt(alternatives):
    _need(len(alternatives)==1)
    return alternatives[0]
