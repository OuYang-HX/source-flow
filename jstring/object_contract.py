"""Object obligations at one explicit argument, retaining the reaching input rows."""
from . import shape_flow
from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved
from .java_default_graph import Allocation, ObjectRun, construction, witness
from .shape_paths import FRAMES, OPERATIONS
from .shape_schema import digest, need

_ASSUMPTIONS = [shape_flow._NOTE,"ordinary Java zero-argument construction of closed final classes",
                "ordinary observation receiver and declared call role, no implicit object conversions",
                "default serial fields, no replacement hooks or external serializers"]


def bind(obj):
    from .contracts import _require, _int, _shape
    _shape(obj,"model","index","flow")
    _require(obj["model"]=="defaultFields","expected a default field question")
    return dict(model=obj["model"],index=_int(obj["index"],0,7),flow=shape_flow.bind(obj["flow"]))


def unknown(reason):
    return dict(kind="object-contract",status="unsupported",comparison="unknown",complete=False,
                assumptions=[],reasons=[reason])


def _summary(classes,routes):
    construction(classes)
    reached,matching,paths = [],[],{}
    example = []
    for i,row in enumerate(routes):
        root = row["root"]
        if root=="skipped":
            continue
        reached.append(i)
        if root=="null":
            continue
        if root not in paths:
            paths[root] = witness(classes,root)
        if paths[root]:
            matching.append(i)
            if not example:
                example = [row["allocation"],*paths[root]]
    need(reached,"the selected call has no reached inputs")
    return dict(inputs=len(routes),reached=reached,matching=matching,witness=example,
                comparison="present" if matching else "absent")


def describe(view,file,node,lang,*,contract):
    try:
        need(lang=="java","expected a Java call")
        run = ObjectRun(view,file,node,contract)
        rows = []
        for reached,value,hops,writes in run.rows():
            row = dict(root="skipped",helpers=hops,writes=writes)
            if reached:
                if value is None:
                    row["root"] = "null"
                else:
                    need(isinstance(value,Allocation),"expected a constructed object or null")
                    row.update(root=value.index,allocation=value.site)
            rows.append(row)
        graph = run.graph.rows
        answer = dict(kind="object-contract",status="solved",complete=True,reasons=[],
                      assumptions=list(_ASSUMPTIONS),site=_at(file,node),argument=_at(file,run.args[contract["index"]]),
                      classes=graph,routes=rows,helpers=run.helpers(),sourceSteps=run.steps,
                      **contract,**_summary(graph,rows))
        answer["evidenceTag"] = digest(answer)
        return answer
    except (Exhausted,IndexLimit,RecursionError) as exc:
        return dict(unknown(str(exc) or "object path budget exceeded"),status="exhausted")
    except (Unsupported,Unresolved) as exc:
        return unknown(str(exc) or "unknown object path")


def _verify_graph(classes):
    from .review_inputs import _site, _member
    from .review_queue import _clear
    need(type(classes) is list and len(classes)<=32)
    total,known = 0,set()
    for row in classes:
        need(_clear(row) and _site(row.get("site")) and type(row.get("marked")) is bool
             and type(row.get("fields")) is list and len(row["fields"])<=16)
        marker = row["site"]["file"],row["site"]["byteOffset"]["start"]
        need(marker not in known)
        known.add(marker)
        total += len(row["fields"])
        need(total<=128)
        end = -1
        for e in row["fields"]:
            need(_clear(e) and _member(row["site"],e.get("site"))
                 and e["site"]["byteOffset"]["start"]>end
                 and e.get("storage") in ("static","transient","default")
                 and e.get("kind") in ("object","primitive","string"))
            end = e["site"]["byteOffset"]["end"]
            if e["kind"]=="object":
                need(type(e.get("to")) is int and 0<=e["to"]<len(classes))
            else:
                need("to" not in e)


def _verify(f,side,path):
    from .review_inputs import _site, _member
    from .review_observations import _point
    from .review_queue import _clear
    need(side["language"]=="java" and _point(side,path) and side.get("matchByteOffset")==side["byteOffset"]
         and _site(f.get("site")) and f["site"]["file"]==path and f["site"]["line"]==side["line"]
         and f["site"]["byteOffset"]==side["byteOffset"] and _member(f["site"],f.get("argument"))
         and f.get("assumptions")==_ASSUMPTIONS and f.get("model")=="defaultFields"
         and type(f.get("index")) is int and 0<=f["index"]<=7)
    flow = shape_flow.bind(f["flow"])
    classes,routes,helpers = f["classes"],f["routes"],f["helpers"]
    _verify_graph(classes)
    need(type(helpers) is list and len(helpers)<=FRAMES and all(map(shape_flow._helper,helpers))
         and type(f["sourceSteps"]) is int and 0<f["sourceSteps"]<=OPERATIONS
         and type(routes) is list and len(routes)==1<<len(flow["booleanInputs"]))
    used = []
    for row in routes:
        need(_clear(row) and type(row.get("helpers")) is list and len(used)+len(row["helpers"])<=FRAMES
             and all(type(i) is int and 0<=i<len(helpers) for i in row["helpers"])
             and type(row.get("writes")) is int and 0<=row["writes"]<=OPERATIONS)
        used.extend(row["helpers"])
        if row.get("root") in ("null","skipped"):
            need("allocation" not in row)
        else:
            need(type(row.get("root")) is int and 0<=row["root"]<len(classes) and _site(row.get("allocation")))
    need(list(dict.fromkeys(used))==list(range(len(helpers))))
    expected = _summary(classes,routes)
    need(all(f[k]==v for k,v in expected.items()) and
         f["evidenceTag"]==digest({k:v for k,v in f.items() if k!="evidenceTag"}))
    return f["model"],f["index"],flow


def check(f,side,path):
    if f.get("comparison")=="present":
        return "match",None
    try:
        if f.get("model")=="write-keys":
            from .write_keys import verify
            return None,verify(f,side,path)
        return None,_verify(f,side,path)
    except (Unsupported,TypeError,ValueError,KeyError,RecursionError):
        return "unverified",None
