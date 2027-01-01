"""Recover a guarded scalar recurrence at a while loop in a plain procedure."""
from .arguments import _at
from .counted_headers import _declaration, _expect, _identifier, _parts
from .loop_syntax import _function, _require, _unit
from .loops import _COMPARE
from .model import children


def _items(node):
    entries = children(node)
    if len(entries)==1 and entries[0].type=="statement_list":
        entries = children(entries[0])
    return entries


def _expression(node):
    if node.type=="expression_statement":
        fields = _parts(node)
        _require(len(fields)==1 or len(fields)==2 and fields[1].type==";")
        return fields[0]
    return node


def _unparen(node):
    while node.type in ("parenthesized_expression","condition_clause"):
        _,node,_ = _expect(node,"(",None,")")
    return node


def _leaf(node,arg,var,limit):
    node = _unparen(node)
    if node.type=="identifier" and node.text in (arg,var):
        return [int(node.text==arg),int(node.text==var),0]
    _require(node.type in ("integer","int_literal","integer_literal","decimal_integer_literal",
                           "number_literal","number") and node.text.isdigit()
             and 1<=len(node.text)<=10 and (len(node.text)==1 or not node.text.startswith(b"0"))
             and int(node.text)<=limit)
    return [0,0,int(node.text)]


def _form(node,arg,limit,var=None):
    # One primitive operation, so a folded expression cannot hide overflow.
    node = _unparen(node)
    if node.type in ("binary_expression","binary_operator"):
        left,op,right = _expect(node,None,None,None)
        _require(op.type in ("+","-"))
        sign = 1 if op.type=="+" else -1
        return [x+sign*y for x,y in zip(_leaf(left,arg,var,limit),_leaf(right,arg,var,limit))]
    if node.type in ("unary_operator","unary_expression"):
        _,value = _expect(node,"-",None)
        return [-x for x in _leaf(value,arg,var,limit)]
    return _leaf(node,arg,var,limit)


def _comparison(node,expected,arg,limit):
    left,op,right = _expect(_unparen(node),None,None,None)
    _require(left.type=="identifier" and left.text==expected)
    operator = {"===":"==","!==":"!="}.get(op.type,op.type)
    _require(operator in _COMPARE)
    return [operator,_form(right,arg,limit)]


def _guard(node,arg,lang,limit):
    branch = _expression(node)
    _require(branch.type in ("if_statement","if_expression"))
    if lang=="python":
        _,condition,_,body = _expect(branch,"if",None,":","block")
    else:
        _,condition,body = _expect(branch,"if",None,None)
    rows = _items(body)
    _require(len(rows)==1)
    ret = _expression(rows[0])
    _require(ret.type in ("return_statement","return_expression") and not children(ret))
    return _comparison(condition,arg,arg,limit)


def _assign(node):
    node = _expression(node)
    _require(node.type in ("assignment","assignment_statement","assignment_expression"))
    name,_,value = _expect(node,None,"=",None)
    if name.type=="expression_list":
        name, = _expect(name,"identifier")
        value, = _expect(value,None)
    return name,value


def _start(node,lang):
    if lang=="python":
        return _assign(node)
    if lang=="rust":
        _,_,name,_,value,_ = _expect(node,"let","mutable_specifier","identifier","=",None,";")
        return name,value
    return _declaration(lang,node,None)


def _action(expr,lang):
    _require(expr.type in ("call","call_expression","method_invocation"))
    name,params = _expect(expr,"identifier",None)
    _expect(params,"(",")")
    return _identifier(name,lang)


def _write(node,lang,arg,var,limit):
    stmt = _expression(node)
    if stmt.type in ("update_expression","inc_statement","dec_statement"):
        seq = _parts(stmt)
        _require(len(seq)==2)
        if seq[0].type!="identifier":
            seq.reverse()
        _require(_identifier(seq[0],lang)==var and seq[1].type in ("++","--"))
        return [0,1,1 if seq[1].type=="++" else -1]
    name,value = _assign(node)
    _require(_identifier(name,lang)==var)
    result = _form(value,arg,limit,var)
    _require(abs(result[1])<=1)
    return result


def describe(file,loop,lang,operation,limit):
    _require(loop.type=={"go":"for_statement","rust":"while_expression"}.get(lang,"while_statement"))
    root = _unit(lang,loop)
    fn,arg,body = _function(lang,root)
    statements = _items(body)
    _require(len(statements) in (2,3) and _expression(statements[-1])==loop)
    admission = _guard(statements[0],arg,lang,limit) if len(statements)==3 else None
    init = statements[-2]
    name,value = _start(init,lang)
    var = _identifier(name,lang)
    _require(len({fn,var,arg})==3)
    start = _form(value,arg,limit)
    if lang=="python":
        _,condition,_,block = _expect(loop,"while",None,":","block")
    else:
        _,condition,block = _expect(loop,"for" if lang=="go" else "while",None,None)
    guard = _comparison(condition,var,arg,limit)
    steps = _items(block)
    action = written = None
    _require(1<=len(steps)<=2)
    first = _expression(steps[0])
    if first.type in ("call","call_expression","method_invocation"):
        word = _action(first,lang)
        _require(word not in (fn,var,arg))
        action = _at(file,first)
        matches = operation is not None and word==operation.encode()
        steps = steps[1:]
    else:
        matches = False
    if steps:
        _require(len(steps)==1)
        update = _write(steps[0],lang,arg,var,limit)
        written = _at(file,steps[0])
    else:
        update = [0,1,0]
    return dict(initializer=_at(file,init),admission=admission,start=start,test=guard,
                update=update,write=written,action=action,selectedAction=matches)
