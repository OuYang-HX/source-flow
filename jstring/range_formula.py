"""Check the observed integer against a declared scale and offset."""
from .loop_intervals import _at, _partition
from .range_program import LOW, HIGH, Machine, limit, merge, need, summarize
from .structure import position


def execution(contract):
    return dict(contract,minAllowed=LOW,maxAllowed=HIGH)


def classify(result,policy):
    below = above = 0
    first = None
    scale,offset = policy["scale"],policy["offset"]
    for row in result["pieces"]:
        low,high,m,n = row[-4:]
        diff = m-scale,n-offset
        for a,b in _partition(low,high,[diff]):
            value = _at(diff,a)
            if value==0:
                continue
            if value<0:
                below += b-a+1
            else:
                above += b-a+1
            if first is None:
                first = dict(input=a,expected=scale*a+offset,actual=m*a+n)
                if len(row)==5:
                    first["route"] = row[0]
    return dict(result,below=below,above=above,mismatches=below+above,firstMismatch=first,
                comparison="present" if below+above else "absent")


def _projection(ev,file,node,policy):
    from .sql_predicate import _field, _lexical, _query
    from .sql_key_ranges import _Keys
    from .sql_projection import _name, _parts
    root = ev.root_of(file)
    need(root and not root.has_error and root.type=="program")
    limit(root.end_byte<=16384 and root.descendant_count<=1024)
    _lexical(root,ev._data[file],pattern=_Keys._number,low=LOW,high=HIGH)
    while node.type in ("term","select_expression"):
        parts = _parts(node)
        need(len(parts)==1,"expected a single unaliased projection")
        node = parts[0]
    value,where,visible = _query(root,node,projection_filter=True)
    refs = []
    extra = {}
    if where is not None:
        from .sql_key_ranges import KeyRange, _partition as filter_keys
        tokens = _parts(where)
        need(len(tokens)==2 and tokens[0].type=="keyword_where","expected a complete WHERE")
        domain = KeyRange(file,where,policy["column"],policy["minParameter"],policy["maxParameter"],1,1<<32)
        plan = filter_keys(tokens[1],visible,domain)
        extra["whereSite"] = position(where)
        extra["filter"] = {k:plan[k] for k in ("ranges","falseRanges","unknownRanges","references")}

    def term(expr,depth):
        limit(depth<=40)
        if expr.type=="field":
            name = _field(expr,visible)
            need(_name(name)==policy["column"].encode(),"unconfirmed formula column")
            refs.append(position(name))
            limit(len(refs)<=64)
            return ["read",0]
        if expr.type=="literal":
            need(_Keys._number.fullmatch(expr.text),"expected a signed integer literal")
            return ["int",int(expr.text)]
        tokens = _parts(expr)
        if expr.type=="parenthesized_expression" and len(tokens)==3:
            return term(tokens[1],depth+1)
        ops = ("+","-","*","/","%") if policy.get("arithmetic")=="finite" else ("+","-","*")
        need(expr.type=="binary_expression" and len(tokens)==3 and tokens[1].type in ops,
             "unsupported integer projection")
        return [tokens[1].type,term(tokens[0],depth+1),term(tokens[2],depth+1)]

    if policy["selection"]=="divisor":
        fields = _parts(value)
        need(value.type=="binary_expression" and len(fields)==3 and fields[1].type in ("/","%"),
             "expected a complete division or remainder projection")
        left,op,right = fields
        projection = ["divisor",term(left,1),term(right,1)]
        extra.update(operator=op.type,leftSite=position(left),operatorSite=position(op),rightSite=position(right))
    else:
        projection = term(value,0)
    return dict(projection=projection,references=refs,**extra)


def project(ev,file,node,policy):
    from .decision_errors import Exhausted, Unsupported
    from .sql_projection import _Budget, _Unknown
    try:
        return _projection(ev,file,node,policy)
    except _Budget as error:
        raise Exhausted("integer projection budget exceeded") from error
    except _Unknown as error:
        raise Unsupported("unconfirmed single-table projection") from error


def _admitted(machine,data):
    states = machine.inputs()
    if "filter" not in data:
        return states
    from .guarded_range import _check_partition
    plan = data["filter"]
    _check_partition(plan,machine.contract)
    ranges = plan["ranges"]
    if not machine.finite:
        return [(a,b,states[0][2]) for a,b in ranges]
    cursor = 0
    admitted = []
    for state in states:
        x = state[0]
        while cursor<len(ranges) and ranges[cursor][1]<x:
            cursor += 1
        if cursor<len(ranges) and ranges[cursor][0]<=x:
            admitted.append(state)
    return admitted


def solve(data,contract):
    mode = contract["selection"]
    if mode=="formula":
        policy = execution(contract)
    elif mode=="divisor":
        policy = dict(contract,minAllowed=0,maxAllowed=0)
    else:
        policy = contract
    machine = Machine(policy,"sql")
    parts = [(*s[:2],machine.argument(data["projection"],s,True)) for s in _admitted(machine,data)]
    summary = summarize(merge(parts),policy)
    if mode=="divisor":
        from .range_divisors import classify as zeros
        return zeros(summary)
    return classify(summary,contract) if mode=="formula" else summary


def verify_projection(f,path,site,contract):
    from .review_observations import _point
    need(not any(k in f for k in ("program","parameter","statementSite","callSite")))
    need(("whereSite" in f)==("filter" in f))
    if "filter" in f:
        where = f["whereSite"]
        need(_point(where,path) and where["byteOffset"]["start"]>=site["end"])
        keys = f["filter"]["references"]
        need(type(keys) is list and 1<=len(keys)<=64)
        last = where["byteOffset"]["start"]
        for p in keys:
            need(_point(p,path) and last<p["byteOffset"]["start"]
                 and p["byteOffset"]["end"]<=where["byteOffset"]["end"])
            last = p["byteOffset"]["end"]
    if contract["selection"]=="divisor":
        from .range_divisors import verify
        verify(f,path,"sql",contract)
    refs = f["references"]
    need(type(refs) is list and len(refs)<=64)
    cursor = site["start"]
    for point in refs:
        need(_point(point,path) and cursor<=point["byteOffset"]["start"]
             and point["byteOffset"]["end"]<=site["end"])
        cursor = point["byteOffset"]["end"]
    result = solve(f,contract)
    todo,count = [f["projection"]],0
    while todo:
        item = todo.pop()
        if item[0]=="read":
            count += 1
        elif item[0]!="int":
            todo.extend(item[1:])
    need(count==len(refs))
    return result
