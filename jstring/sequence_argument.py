"""Snapshot an array at a selected direct argument, before the call takes effect."""
from . import handle_syntax, sequence_cells as cells, sequence_managed as managed, sequence_native as native
from . import sequence_helpers as helpers, sequence_state as storage
from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved
from .event_order import _Unknown
from .model import children

NOTE = "observe arguments before the direct call, sibling expressions have no effects"
COUNT = "a sibling integer argument denotes payload units before the marker"


def _operand(lang,node):
    if node.type=="identifier":
        return "array",node
    if node.type==storage._TARGET.get(lang,"subscript_expression"):
        array,index = (native._slot if lang in storage._NATIVE else managed._access)(lang,node)
        return "cell",array,index
    return "integer",helpers._integer(lang,node,{})


def _inspect(ev,file,node,unit,policy,prefix):
    lang,fn = unit.lang,unit.node
    storage._require(lang!="sql" and fn.parent and fn.parent.type==storage._TOP.get(lang,"program")
                     and node.type=="identifier","expected an array argument in a plain function")
    root = ev.root_of(file) if lang in ("c","cpp") else fn
    storage._check_size(root)
    if lang in ("c","cpp"):
        storage._require(not any(t in root.text for t in (b"#",b"??",b"%:")),
                         "ambiguous preprocessor context")
    arglist = node.parent
    call = arglist.parent if arglist else None
    stmt = call.parent if call else None
    storage._require(stmt and stmt.type=="expression_statement" and children(stmt)==[call]
                     and arglist==call.child_by_field_name("arguments"),
                     "expected a standalone direct call")
    _,args = handle_syntax.call(call,lang)
    storage._require(1<=len(args)<=16 and node in args,"select the entire array argument")
    operands = tuple(_operand(lang,arg) for arg in args)
    if lang in storage._NATIVE:
        if lang=="go":
            storage._require(fn.child_by_field_name("name").text!=b"int","ambiguous Go int")
        if prefix is None:
            rows = native._statements(lang,fn)
        mutable = set()

        def lower(row):
            return native.statement(lang,row,mutable)
    else:
        if prefix is None:
            rows = managed._body(lang,fn)

        def lower(row):
            return managed._statement(lang,row)

    if prefix is None:
        storage._require(stmt in rows,"expected an unconditional argument observation")
        prefix = rows[:rows.index(stmt)]
    read = ("observe",stmt,node,operands)
    plan = None
    if "helpers" in policy:
        plan = helpers.Expansion(ev,file,unit)
        ops = plan.lower(prefix,read,lower)
    else:
        ops = (*(lower(row) for row in prefix),read)
    solution = cells.run(lang,ops)
    result = storage._render(file,lang,node,solution,None,None)
    if plan:
        result["assumptions"].append(helpers.NOTE)
        result["calls"] = plan.calls
    result["assumptions"].append(NOTE)
    info = dict(selection="argument",call=_at(file,call),argumentIndex=args.index(node),argumentCount=len(args))
    if "countArgument" in policy:
        index = policy["countArgument"]
        storage._require(index<len(args) and solution.arguments[index] is not None,
                         "expected a known sibling count argument")
        info.update(countArgument=index,countSite=_at(file,args[index]),declared=solution.arguments[index])
    result["argument"] = info
    return result


def valid(f,config,path):
    from .review_inputs import _site, _member
    call,i,n = f["call"],f["argumentIndex"],f["argumentCount"]
    if (type(n) is not int or not 1<=n<=16 or type(i) is not int or not 0<=i<n
            or not _site(call) or call["file"]!=path or not _member(call,f["site"])):
        return False
    if "countArgument" not in config:
        return "countArgument" not in f and "countSite" not in f
    j = config["countArgument"]
    if j==i or j>=n or not _member(call,f["countSite"]):
        return False
    left,right = (f["site"],f["countSite"]) if i<j else (f["countSite"],f["site"])
    return left["byteOffset"]["end"]<right["byteOffset"]["start"]


def recover(ev,file,node,unit,policy,prefix=None):
    try:
        return _inspect(ev,file,node,unit,policy,prefix)
    except IndexLimit as issue:
        raise Exhausted("sequence argument index limit exceeded") from issue
    except (_Unknown,Unresolved) as issue:
        raise Unsupported("unresolved sequence argument") from issue
