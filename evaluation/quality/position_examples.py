"""Post-implementation checks of positional and written-key contracts.

Each inert drawing question has a single call. Every requirement is
external, including the key policy before the outer object is materialized.
There is no inference of a compiler diagnostic, use of a value or runtime
handling. These rows cannot remove a review item.
"""
from __future__ import annotations

from collections import Counter

from . import classroom_positions
from .replay import _check, _json
from .structural import _sha

NAMES = {235: "outer-object-construction-requires-unique-fields",
         236: "only-listed-fields-at-call-boundary",
         685: "expanded-argument-count-in-declared-window",
         687: "bound-coordinate-in-declared-interval"}
SELECTORS = {"position-"+ext: "call" if ext == "py" else "call_expression"
             for ext in ("js", "ts", "tsx", "ets", "py")}


def _span(prefix, token):
    start = len(prefix.encode())
    return dict(start=start, end=start+len(token.encode()))


def _calls(ext):
    typed = ext != "js"
    suffix = ": number" if typed else ""
    for values in ((), (2,), (3, 8), (4, 7, 5), (9, 2, 3, 6), (1, 4, 2, 6, 7)):
        header = ("// 色板\nfunction tint(...samples"+(": number[]" if typed else "")+")"+suffix+
                  " { return 1; }\nfunction frame()"+suffix+" { return ")
        args = ", ".join(map(str,values))
        for spread in (False, True):
            if not values and spread:
                continue
            call = "tint("+("...["+args+"]" if spread else args)+")"
            spec = dict(target=_span("// 色板\nfunction ","tint"),required=[],minimum=2,maximum=4)
            count = len(values)
            yield (header,call,spec,dict(cwe=685,count=count,written=1 if spread else count,
                                        changed=count<2 or count>4))
    for value in (0, 1, 2, 7, 8, 9):
        start = "// 坐标\nfunction place("
        decl = "left"+suffix+", "
        formals = decl+"top"+suffix
        for alias in (False,True):
            init = "const row"+suffix+" = "+str(value)+"; " if alias else ""
            header = (start+formals+")"+suffix+" { return top; }\nfunction compose()"+suffix+" { "+
                      init+"return ")
            arg = "row" if alias else str(value)
            prefix = "place(16, "
            anchor = _span(start+decl,"top")
            spec = dict(target=_span("// 坐标\nfunction ","place"),required=[anchor],minimum=2,maximum=2)
            yield (header,prefix+arg+")",spec,
                   dict(cwe=687,changed=value<2 or value>7,coordinate=value,span=_span(header+prefix,arg)))


def _key_calls(ext):
    py = ext=="py"
    if py:
        start, name = "# 画布\ndef ", "draw"
        prefix = start+name+"(**"
        header = prefix+"options):\n    pass\ndef show():\n    return "
    else:
        start, name = "// 画布\nfunction ", "draw"
        prefix = start+name+"("
        header = prefix+"options"+("" if ext=="js" else ": object")+") {}\nfunction show() { return "
    schema = [dict(name=s,required=False) for s in ("row","col","color")]
    spec = dict(target=_span(start,name),parameter=_span(prefix,"options"),keys=schema,closed=True,unique=True)
    for key in ("row","col","color","cols","weight","depth"):
        if py:
            actual = [key+"=7", "**{'"+key+"': 8}"]
        else:
            actual = ["{"+key+": 7}", "{...{"+key+": 8}}"]
        for arg in actual:
            yield (header,name+"("+arg+")",spec,
                   dict(cwe=236,changed=key in {"cols","weight","depth"},entries=1))
    if not py:
        # Each nested literal contributes its effective keys once. Keep the
        # two outer entries distinct until applying the uniqueness policy.
        for left,right in (("row","col"),("row","row"),("col","row"),("col","col"),
                           ("col","color"),("color","color")):
            arg = "{...{"+left+": 1}, ...{"+right+": 2}}"
            yield header,name+"("+arg+")",spec,dict(cwe=235,changed=left==right,entries=2)


def freeze():
    queries, labels = [], []
    for ext in ("js","ts","tsx","ets","py"):
        batches = []
        if ext in {"js","tsx","ets"}:
            batches.append(_calls(ext))
        if ext != "ets":
            batches.append(_key_calls(ext))
        for batch in batches:
            for header,call,spec,label in batch:
                data = header+call+("\n" if ext=="py" else "; }\n")
                fact = "argument_slots" if "minimum" in spec else "named_inputs"
                q = dict(file="Canvas."+ext,span=_span(header,call),source=data,fact=fact,contract=spec,
                         anchor="position-"+ext)
                if label["cwe"]==687:
                    q["range"] = [2,7]
                key = _sha(_json(q))
                queries.append(dict(q,id=key))
                labels.append(dict(label,id=key))
    _check(len({q["id"] for q in queries})==len(queries),"duplicate contract")
    return queries, labels


def population(queries):
    inputs = {}
    for q in queries:
        ext = q["file"].split(".")[-1]
        key = q["id"]
        name = "case"+key[:16]+"."+ext
        _check(name not in inputs,"duplicate input id")
        inputs[name] = (key,q["source"],[[q["anchor"],q["span"]["start"],q["span"]["end"]]])
    _check(len({(q["file"],q["source"]) for q in queries})==len(inputs),"reused source")
    return inputs


def manifest():
    q,y = freeze()
    return dict(**classroom_positions.inventory(population(q),SELECTORS),questions=_sha(_json(q)),
                labels=_sha(_json(y)),classes=Counter(str(r["cwe"]) for r in y))


def predict(queries,reverse=False):
    from jstring import Inspector

    observations = []
    for q in reversed(queries) if reverse else queries:
        file = q["file"]
        v = Inspector({file:q["source"]})
        def ask():
            return v.assess(file,**q["span"],fact=q["fact"],contract=q["contract"])
        resp = ask()
        result = dict(id=q["id"],call=resp)
        f = resp["facts"][q["fact"]]
        if f["complete"] and "range" in q:
            # Use the selected parameter's actual site from the answer.
            # No oracle coordinates are available during a query.
            matches = [p for p in f["parameters"] if p["byteOffset"]==q["contract"]["required"][0]]
            if len(matches)==1 and len(matches[0]["arguments"])==1:
                item = f["arguments"][matches[0]["arguments"][0]]
                result["state"] = v.at(file,**item["byteOffset"],facts="state")
        _check(ask()==resp, "unstable call response")
        observations.append(result)
    return sorted(observations,key=lambda r:r["id"])


def grade(q,y,row):
    _check(q["id"]==y["id"]==row["id"], "changed question")
    r = row["call"]
    _check(r["file"]==q["file"] and r["byteOffset"]==q["span"] and
           list(r["facts"])==[q["fact"]], "different selected call")
    a = r["facts"][q["fact"]]
    if not a["complete"]:
        _check(a["reasons"] and not a.get("comparison"),"partial assertion")
        return "unknown",None
    _check(a["assumptions"] and not a["reasons"] and a["call"]["byteOffset"]==q["span"] and
           a["target"]["byteOffset"]==q["contract"]["target"], "wrong call binding")
    c = a["comparison"]
    if y["cwe"]==687:
        if "state" not in row or not row["state"]["facts"]["state"]["complete"]:
            return "unknown",None
        state = row["state"]
        value = state["facts"]["state"]
        _check(state["file"]==q["file"] and state["byteOffset"]==y["span"] and
               value["kind"]=="integer" and type(value.get("value")) is int and
               value["value"]==y["coordinate"] and c["status"]=="satisfied" and
               c["required"]==[1] and a["arguments"][1]["parameter"]==1, "unverified argument")
        lo,hi = q["range"]
        actual = not lo<=value["value"]<=hi
    else:
        actual = c["status"]=="violated"
        _check(c["status"] in {"violated","satisfied"}, "uncertain contract")
        if y["cwe"]==685:
            _check(a["count"]==y["count"] and a["written"]==y["written"] and
                   actual==(c["count"]!="in-range"),"wrong expanded count")
        else:
            _check(a["stage"]==("binding" if q["file"].endswith(".py") else "object") and
                   a["effective"] is not None and len(a["entries"])==y["entries"] and
                   a["parameter"]["byteOffset"]==q["contract"]["parameter"] and
                   not a["collapsed"] and not c["missing"],"unverified key delivery")
            _check(c["duplicates"]==([[0,1]] if y["cwe"]==235 and actual else []) and
                   c["unsupported"]==([0] if y["cwe"]==236 and actual else []),
                   "wrong evidence for key comparison")
    return ("conditional" if actual==y["changed"] else "incorrect"),actual
