"""Compare a selected Boolean expression with an explicit ordinal specification."""
from .arguments import _at
from .boolean_domain import _domain, _evaluate
from .decision_errors import Exhausted, InvalidInput, Unsupported
from .shape_schema import digest


def unknown(reason):
    return dict(kind="boolean-contract",status="unsupported",complete=False,
                reasons=[reason],assumptions=[],comparison="unknown")


def _read(form,sql,*,tree=False):
    """Accept a closed, bounded expression grammar. Never interpret user text."""
    from .contracts import _require
    remaining = 512
    used = []

    def parse(row,depth=0):
        nonlocal remaining
        remaining -= 1
        _require(depth<=64 and remaining>=0,"Boolean expression budget exceeded")
        _require(type(row) is (tuple if tree else list) and len(row) in (2,3) and type(row[0]) is str,
                 "expected a Boolean expression")
        op,arg = row[:2]
        if len(row)==2:
            if op=="input":
                _require(type(arg) is int and 0<=arg<16,"expected an input index from zero to fifteen")
                used.append(arg)
            elif op=="constant":
                _require(type(arg) is bool or sql and arg is None,"invalid Boolean literal")
            elif op=="not":
                arg = parse(arg,depth+1)
            else:
                raise InvalidInput("invalid Boolean operator or arity")
            return op,arg
        if sql and op=="is":
            _require(type(row[2]) is bool or row[2] is None,"IS requires a truth value")
            return op,parse(arg,depth+1),row[2]
        _require(op in ("and","or","eq","ne"),"invalid binary Boolean operator")
        return op,parse(arg,depth+1),parse(row[2],depth+1)

    return parse(form),used


def _public(form):
    return [_public(item) for item in form] if type(form) is tuple else form


def bind(obj):
    from .contracts import _require, _shape
    _require(type(obj) is dict and obj.get("inputs") in ("parameters","columns"),
             "expected parameter or column order")
    sql = obj["inputs"]=="columns"
    _shape(obj,"inputs","expected","relation",*(("nulls",) if sql else ()))
    _require(obj["relation"]=="truth" or sql and obj["relation"]=="where",
             "expected truth or SQL where")
    if sql:
        _require(obj["nulls"] in ("absent","possible"),"expected absent or possible SQL NULLs")
    expected,_ = _read(obj["expected"],sql)
    return dict(obj,expected=_public(expected))


def _notes(policy):
    if policy["inputs"]=="columns":
        return ["independent Boolean columns in first-read order, no catalog checks",
                "PostgreSQL built-in operators and transform_null_equals off",
                "NULL "+policy["nulls"]+" for every input column, only TRUE passes WHERE",
                "last input varies fastest, false then true then NULL when allowed"]
    return ["independent primitive Boolean parameters in declaration order",
            "ordinary function entry, without preprocessing or external bindings",
            "last input varies fastest, false then true"]


def _compare(actual,expected,count,policy):
    if type(count) is not int or not 1<=count<=16:
        raise Unsupported("expected one to sixteen Boolean inputs")
    _,_,columns,full = _domain((policy.get("nulls")=="possible",)*count)
    left = _evaluate(actual,columns,full)
    right = _evaluate(expected,columns,full)
    passed = left.yes ^ right.yes
    truth = passed | (left.no ^ right.no)
    mismatch = passed if policy["relation"]=="where" else truth
    first = (mismatch & -mismatch).bit_length()-1 if mismatch else None
    return dict(rows=full.bit_length(),different=truth.bit_count(),whereChanged=passed.bit_count(),
                added=(left.yes & ~right.yes).bit_count(),removed=(right.yes & ~left.yes).bit_count(),
                firstDifference=first,comparison="present" if mismatch else "absent")


def describe(flow,file,node,unit,*,contract):
    try:
        return _solve(flow,file,node,unit,contract)
    except (Unsupported,Exhausted) as issue:
        return dict(unknown(str(issue)),status=issue.reason.value)
    except RecursionError:
        return dict(unknown("Boolean formula nesting limit exceeded"),status="exhausted")


def _solve(flow,file,node,unit,contract):
    sql = unit.lang=="sql"
    if sql != (contract["inputs"]=="columns"):
        raise Unsupported("input order does not match this language")
    if sql:
        from .boolean_sql import extract
    else:
        from .boolean_expression import extract
    tree,decls,uses = extract(flow,file,node,unit,None)
    count = len(decls)
    expected,requested = _read(contract["expected"],sql)
    if any(i>=count for i in requested):
        raise Unsupported("missing expected Boolean input")
    actual,used = _read(tree,sql,tree=True)
    if [i for i,_ in uses]!=used:
        raise Unsupported("unconfirmed operand order")
    delta = _compare(actual,expected,count,contract)
    data = dict(kind="boolean-contract",status="solved",complete=True,assumptions=_notes(contract),
                reasons=[],policy=contract,inputCount=count,relation=contract["relation"],
                inputOrder=contract["inputs"],site=_at(file,node),actual=_public(actual),
                declarations=[_at(file,p) for p in decls],
                reads=[dict(index=i,**_at(file,p)) for i,p in uses],**delta)
    data["evidenceTag"] = digest(data)
    return data


def check(f,side,path):
    """Re-evaluate both formulae and verify the input/operand binding positions."""
    from .review_inputs import _site
    bad = "unverified",None
    if f.get("comparison")!="absent":
        return ("mismatch" if f.get("comparison")=="present" else "unknown"),None
    try:
        policy = bind(f["policy"])
        sql = side["language"]=="sql"
        count = f["inputCount"]
        decls,reads,site = f["declarations"],f["reads"],f["site"]
        if (sql!=(policy["inputs"]=="columns") or f["assumptions"]!=_notes(policy)
                or f["relation"]!=policy["relation"] or f["inputOrder"]!=policy["inputs"]
                or not _site(site) or site["file"]!=path or site["byteOffset"]!=side["byteOffset"]
                or type(count) is not int or not 1<=count<=16 or type(decls) is not list or len(decls)!=count
                or type(reads) is not list or len(reads)>512):
            return bad
        actual,used = _read(f["actual"],sql)
        expected,requested = _read(policy["expected"],sql)
        if any(i>=count for i in (*used,*requested)) or len(used)!=len(reads):
            return bad
        a,b = site["byteOffset"]["start"],site["byteOffset"]["end"]
        earlier = a
        first = {}
        for i,p in zip(used,reads,strict=True):
            if (not _site(p) or p["file"]!=path or type(p["index"]) is not int or p["index"]!=i
                    or not earlier<=p["byteOffset"]["start"]<p["byteOffset"]["end"]<=b):
                return bad
            first.setdefault(i,p["byteOffset"])
            earlier = p["byteOffset"]["end"]
        previous = 0
        for i,p in enumerate(decls):
            if not _site(p) or p["file"]!=path or previous>p["byteOffset"]["start"]:
                return bad
            if sql and first.get(i)!=p["byteOffset"] or not sql and p["byteOffset"]["end"]>a:
                return bad
            previous = p["byteOffset"]["end"]
        delta = _compare(actual,expected,count,policy)
        if any(type(f[k]) is not type(v) or f[k]!=v for k,v in delta.items()):
            return bad
        if f["evidenceTag"]!=digest({k:v for k,v in f.items() if k!="evidenceTag"}):
            return bad
        return None,(policy,count)
    except (KeyError,TypeError,ValueError,RecursionError,Exhausted,Unsupported,InvalidInput):
        return bad
