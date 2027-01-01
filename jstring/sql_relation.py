"""Use the integer relation domain at one explicit SQL projection call."""
from . import argument_relation as relation, argument_tail as suffix
from .argument_dependency import dependencies
from .argument_sources import _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import _POSITIONAL_LIMIT
from .sql_columns import _Query, _ref
from .sql_projection import _Budget, _Unknown, _budget, _need, _parts, _tokens
from .sql_window import AGGREGATES, arguments

_LIMIT = "SQL argument relation limit exceeded"
_SITE = "expected a plain function in the outer SELECT list"
_ASSUMPTIONS = ("PostgreSQL unquoted names and one explicit input heading",
                "independent non-null integer inputs in the supplied range, ordinary signed arithmetic",
                "value expressions only, no implicit conversion, catalog, row selection or function execution")


def _statement(node):
    for _ in range(8):
        if node is None:
            break
        if node.type=="statement":
            _need(node.parent and node.parent.type=="program" and not node.has_error,_SITE)
            _budget(node.descendant_count<=4096 and node.end_byte-node.start_byte<=262144,_LIMIT)
            return node
        node = node.parent
    raise _Unknown(_SITE)


def _proof(f):
    return suffix._digest([f["entry"],f["parameters"],f["site"],f["nodes"],f["roots"],
                           f["tests"],f["model"],f["comparison"],f["bindingTag"]])


def describe(ev,file,node,lang,*,contract):
    try:
        _need(lang=="sql" and node and node.type=="invocation",_SITE)
        statement = _statement(node)
        _tokens(statement,ev._data[file],scoped=True)
        q = _Query(file,contract["entry"])
        outputs = q.heading(statement)
        scopes = [scope for expr,scope,_ in outputs if expr==node]
        _need(len(scopes)==1,_SITE)
        parts = _parts(node)
        _need(parts and _ref(parts[0]) not in AGGREGATES and parts[-1].type==")",_SITE)
        args = arguments(parts)
        _budget(len(args)<=_POSITIONAL_LIMIT,_LIMIT)
        model = contract["model"]
        if model=="tail":
            arg,tail = suffix.select(args,contract,terms=True)
            contract = dict(contract,available=len(args)-contract["fixed"])
            args = (arg,)
        size = len(contract["forms"][0])-1 if model in relation.FORM_MODELS else len(relation.AXES[model])
        _need(len(args)==size,"unexpected number of projected arguments")
        roots = [q.visit(expr,scopes[0]) for expr in args]
        slots = [_at(file,t) for t in q.slots]
        vectors = dependencies(q.nodes,range(len(q.nodes)),slots)[0]
        for row,bits in zip(q.nodes,vectors,strict=True):
            row["comparison"] = "parameter-component" if bits else "literal-only"
        result = relation.solve(ev._data,q.nodes,roots,contract)
    except (_Budget,Exhausted,RecursionError) as exc:
        return dict(relation.unknown(str(exc) or _LIMIT),status="exhausted")
    except (_Unknown,Unsupported) as exc:
        return relation.unknown(str(exc) or _SITE)
    f = dict(result,kind="argument-relation",model=model,scope="sql-projection-components",
             status="solved",complete=True,reasons=[],site=_at(file,node),entry=_at(file,q.entry),
             parameters=slots,nodes=q.nodes,roots=roots,root=0,
             openParameters=sum(p["kind"]=="parameter" for p in q.nodes),indexUsed=False,invocations=0,
             bindingTag=suffix._digest({k:v for k,v in contract.items() if k!="available"}),
             assumptions=list(_ASSUMPTIONS))
    if model=="tail":
        suffix.attach(f,tail,contract)
    f["projectionTag"] = _proof(f)
    return f


def verify(f,path):
    from .review_inputs import _site, _member
    slots,entry = f.get("parameters"),f.get("entry")
    if (not _site(entry) or entry["file"]!=path or type(slots) is not list or not 1<=len(slots)<=8
            or not all(_site(s) and _member(entry,s) for s in slots)
            or any(a["byteOffset"]["end"]>=b["byteOffset"]["start"] for a,b in zip(slots,slots[1:]))
            or f["callerCases"]!=1 or f["invocations"] or f["indexUsed"]
            or type(f.get("bindingTag")) is not str or len(f["bindingTag"])!=64
            or f["assumptions"]!=list(_ASSUMPTIONS)+([suffix._NOTE] if f["model"]=="tail" else [])):
        return False
    try:
        bits = dependencies(f["nodes"],range(len(f["nodes"])),slots)[0]
        return (all(row["comparison"]==("parameter-component" if value else "literal-only")
                    for row,value in zip(f["nodes"],bits,strict=True))
                and f.get("projectionTag")==_proof(f))
    except (Unsupported,TypeError,ValueError,RecursionError):
        return False
