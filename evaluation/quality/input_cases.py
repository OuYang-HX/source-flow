"""Fixed classroom specifications and independent enumerations. No engine imports."""
from __future__ import annotations

from itertools import product

from . import byte_order as digits, predicate_table as portable
from .semantic_cases import LANG, digest, require

NAMES = {
    1284: "quantity-of-paint-portions-not-in-declared-set",
    1285: "palette-index-must-be-an-existing-position",
    1288: "three-ruler-marks-must-be-ordered",
    1023: "equality-omits-a-required-coordinate",
    1025: "comparison-pairs-different-coordinate-roles",
    198: "unsigned-channel-order-does-not-match-incoming-format",
}
# An earlier measurement already owns each of these cells.
PRIOR = {(1023, "java"), (1025, "java"), (198, "py")}
KINDS = {
    "java":"method_declaration", "py":"function_definition", "js":"function_declaration",
    "ts":"function_declaration", "tsx":"function_declaration", "ets":"function_declaration",
    "go":"function_declaration", "rs":"function_item", "c":"function_definition",
    "cpp":"function_definition", "sql":"where",
}
SELECTORS = {"observe-"+ext:kind for ext,kind in KINDS.items()}
SELECTORS.update({"digits-"+ext:"binary_operator" if ext=="py" else "binary_expression" for ext in LANG})


def _specifications():
    """Expressions are data. The corresponding sets below come from paper definitions."""
    yield 1284, [(-2,5)], lambda x: x in {1,2,3}, (
        ("x <= 3", lambda x:x not in (4,5)),
        ("x >= 0 & x < 4", lambda x:x in range(4)),
        ("x >= 1 & x <= 3", lambda x:x in range(1,4)),
        ("4 > x & 0 < x", lambda x:x in range(1,4)),
    )
    yield 1285, [(-1,5),(1,4)], lambda x,y:x in range(y), (
        ("x <= y & x >= 0", lambda x,y:x in range(y+1)),
        ("y > x", lambda x,y:x in range(-1,y)),
        ("x < y & x >= 0", lambda x,y:x in range(y)),
        ("0 <= x & y > x", lambda x,y:x in range(y)),
    )
    yield 1288, [(0,3)]*3, lambda x,y,z:list((x,y,z))==sorted((x,y,z)), (
        ("x <= y & x <= z", lambda x,y,z:min(x,y,z)==x),
        ("y <= z & x <= z", lambda x,y,z:max(x,y,z)==z),
        ("x <= y & y <= z", lambda x,y,z:x==min(x,y,z) and z==max(x,y,z)),
        ("z >= y & y >= x", lambda x,y,z:(x,y,z)==tuple(sorted((x,y,z)))),
    )
    match = lambda x,y,z,w:(x,y)==(z,w)
    aligned = ("x = z & y = w", match)
    reversed_ = ("w = y & z = x", match)
    # Non-null input coordinates. Range checks on y,w do not compare their roles.
    yield 1023, [(0,2)]*4, match, (
        ("x = z & y >= 0 & w >= 0", lambda x,y,z,w:x==z),
        ("y = w & x <= 2 & z <= 2", lambda x,y,z,w:y==w),
        aligned, reversed_,
    )
    yield 1025, [(0,2)]*4, match, (
        ("x = w & y = z", lambda x,y,z,w:(x,y)==(w,z)),
        ("x = y & z = w", lambda x,y,z,w:len({x,y})==len({z,w})==1),
        ("x = z & w = y", match), ("z = x & y = w", match),
    )


def _table(ext,code,box,required,expr,actual):
    sql = ext=="sql"
    conjunction = "AND" if sql else "and" if ext=="py" else "&&"
    equal = "=" if sql else "===" if ext in {"js","ts","tsx","ets"} else "=="
    expression = expr.replace(" & "," "+conjunction+" ").replace(" = "," "+equal+" ")
    domain = [list(range(lo,hi+1)) for lo,hi in box]
    if sql:
        # A NULL first axis never passes these quantity and index tests.
        if code in (1284,1285):
            domain[0].insert(1,None)
        start = "-- 纸面\nSELECT * FROM palette "
        clause = "WHERE "+expression
        site = portable._position(start, clause)
        source = start+clause+"\n"
        axes = []
        for i,values in enumerate(domain):
            key = "xyzw"[i]
            offset = clause.index(key)
            reference = portable._position(start+clause[:offset],key)
            axes.append(dict(index=i,reference=reference,sort="integer",values=values))
        contract = dict(columns=[dict(**a["reference"]["byteOffset"],values=a["values"]) for a in axes])
        fact,field = "sql_predicate","columns"
    else:
        source,site,_,refs = portable._source(LANG[ext],"i"*len(box),expression,"")
        axes = [dict(index=i,declaration=p,sort="integer",interval=list(box[i])) for i,p in enumerate(refs)]
        contract = dict(intervals=list(map(list,box)))
        fact,field = "predicate_table","parameters"
    grid = list(product(*domain))
    wanted = [i for i,p in enumerate(grid) if None not in p and required(*p)]
    passed = [i for i,p in enumerate(grid) if None not in p and actual(*p)]
    nulls = [i for i,p in enumerate(grid) if None in p]
    mask = lambda members: "".join("1" if i in members else "0" for i in range(len(grid)))
    first = lambda members: list(grid[min(members)]) if members else None
    extra = set(passed)-set(wanted)
    missing = set(wanted)-set(passed)
    contract["accepted"] = mask(wanted)
    expect = {field:axes,"inputs":len(grid),"trueBits":mask(passed),"trueWitness":first(passed)}
    no = set(range(len(grid)))-set(passed)-set(nulls)
    expect.update(falseBits=mask(no),falseWitness=first(no),counts=dict(true=len(passed),false=len(no)))
    if sql:
        expect.update(unknownBits=mask(nulls),unknownWitness=first(nulls),passed=len(passed),clause="where")
        expect["counts"]["unknown"] = len(nulls)
    expect["acceptance"] = dict(matches=not (extra or missing),extraCount=len(extra),missingCount=len(missing),
                                extraWitness=first(extra),missingWitness=first(missing))
    q = dict(source=source,file="Tile."+ext,site=site,fact=fact,contract=contract,selector="observe-"+ext)
    return q,dict(code=code,changed=bool(extra or missing),expect=expect)


def _channels(ext):
    """A two-octet paper format. Reverse the required order without changing the source."""
    language = LANG[ext]
    for a,b in ((0,1),(1,0)):
        expr = digits._KEYS[a]+" | ("+digits._KEYS[b]+" << 8)"
        for required in ("little","big"):
            row,expect = digits._case(language,"format",expr,digits._layout(a,b),required=required)
            if ext=="js":
                row["contract"]["numberInputs"] = True
                # Untyped JavaScript has a separate explicit Number precondition.
                # Bitwise OR always returns a signed 32-bit Number.
                expect["result"] = dict(bits=32,signed=True,widthKind="number")
            site = dict(line=expect["line"],byteOffset=row["site"])
            q = dict(file=row["file"],source=row["source"],site=site,contract=row["contract"],
                     fact="byte_order",selector="digits-"+ext)
            yield q,dict(code=198,changed=(a==0)!=(required=="little"),expect=expect)


def freeze():
    questions,labels = [],[]
    for ext in KINDS:
        pairs = []
        for code,box,required,forms in _specifications():
            pairs.extend(_table(ext,code,box,required,expr,actual) for expr,actual in forms)
        if ext in LANG:
            pairs.extend(_channels(ext))
        for q,label in pairs:
            q["id"] = digest(q)
            questions.append(q)
            labels.append(dict(label,id=q["id"]))
    require(len(questions)==len({q["id"] for q in questions})==260,"changed classroom problem count")
    return questions,labels


def population(questions):
    cases = {}
    for q in questions:
        identity = digest([q["file"],q["source"]])
        filename = "case"+identity[:18]+"."+q["file"].split(".")[-1]
        key,source,sites = cases.setdefault(filename,(identity,q["source"],[]))
        require(key==identity and source==q["source"],"fixture identity collision")
        span = q["site"]["byteOffset"]
        wanted = [q["selector"],span["start"],span["end"]]
        if wanted not in sites:
            sites.append(wanted)
    return cases
