"""Bind an exact source selection to the instruction that evaluates it."""
from . import handle_syntax
from .model import children
from .name_checks import _name
from .range_program import need
from .structure import position
from .ticket_returns import _return_expression


def _statement(node,lang):
    outer = node.parent
    need(outer,"missing enclosing statement")
    if lang=="rust" and outer.type=="block" and outer.parent.type=="function_item":
        need(children(outer)[-1]==node,"expected a terminal expression")
        return node,"tail"
    for _ in range(5):
        if outer.type not in ("variable_declarator","init_declarator","expression_list",
                              "assignment","assignment_expression","return_expression"):
            break
        if outer.type=="return_expression" and outer.parent.type!="expression_statement":
            break
        outer = outer.parent
        need(outer,"missing enclosing statement")
    if outer.type in ("return_statement","return_expression") or (
            lang=="rust" and outer.type=="expression_statement" and children(outer)
            and children(outer)[0].type=="return_expression"):
        need(_return_expression(outer,lang)==node,"select the entire return expression")
        return outer,"return"
    target,value,_ = handle_syntax.statement(outer,lang)
    need(target and value==node,"select the entire right-hand side")
    _name(target)
    return outer,"local"


def locate(node,lang,contract):
    mode = contract["selection"]
    if mode=="argument":
        return node,contract,{}
    group = node.parent
    if group and group.type in ("arguments","argument_list") and group.parent:
        owner = group.parent
        from .range_targets import selected
        args = selected(owner,lang,contract)
        need(args.count(node)==1 and len(args)<=16,"expected one direct argument")
        i = args.index(node)
        return owner,dict(contract,argument=i),dict(callSite=position(owner),argumentIndex=i)
    need(mode!="capture","select one complete positional argument")
    stmt,context = _statement(node,lang)
    return stmt,dict(contract,argument=0),dict(statementSite=position(stmt),context=context)


def verify(f,selected,policy,path,lang):
    from .review_observations import _point
    mode = policy["selection"]
    if "context" in f:
        context = f["context"]
        need(mode in ("element","divisor","value","formula") and context in ("return","local","tail")
             and (context!="tail" or lang=="rust") and "callSite" not in f and "argumentIndex" not in f)
        site = f["statementSite"]
        need(_point(site,path) and (context=="tail")== (site==selected))
        return site,(0,selected),dict(policy,argument=0)
    need("statementSite" not in f)
    if mode=="argument":
        need("callSite" not in f and "argumentIndex" not in f)
        return selected,None,policy
    site = f["callSite"]
    need(_point(site,path))
    return site,(f["argumentIndex"],selected),dict(policy,argument=f["argumentIndex"])
