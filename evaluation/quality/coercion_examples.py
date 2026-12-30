"""Post-implementation numeric representation checks, independently specified.

The declared requirements are external. Only those exact statements are
queried. These new exercises never replace prior cells or score other
members of a CWE family. No code under inspection is executed.
"""
from __future__ import annotations

from collections import Counter

from . import classroom_positions
from .replay import _check, _json
from .structural import _sha

NAMES = {192: "number-coercion-must-preserve-integral-coordinate",
         681: "promoted-sum-must-fit-unsigned-storage"}
SELECTORS = {**{"operation-"+e: "binary_expression" for e in ("js","ts","tsx")},
             **{"store-"+e: "assignment_expression" for e in ("c","cpp")}}


def _location(text, expr):
    raw = text.encode()
    start = raw.index(expr.encode())
    return dict(start=start,end=start+len(expr.encode()))


def freeze():
    queries, labels = [], []
    for ext in ("js", "ts", "tsx"):
        # Bit identity with zero asks whether ToInt32 preserves this
        # specified mathematical integer. No shift or update is involved.
        for op in ("|", "^"):
            for n in (-4294967301, -2147483650, -2147483648, -4097, 0,
                      2147483647, 2147483648, 4294967303):
                expr = f"{n} {op} 0"
                body = f"// 画板\nfunction column() {{ return {expr}; }}\n"
                signed = (n+2**31) % 2**32 - 2**31
                pos = _location(body, expr)
                key = len(queries)
                queries.append(dict(id=key, file=f"column{key}.{ext}", source=body, span=pos,
                                    anchor="operation-"+ext, fact="number_bits",
                                    contract=dict(required="mathematical-integer")))
                labels.append(dict(id=key, cwe=192, changed=signed!=n, original=n,
                                   result=signed, op=op))
    for ext in ("c","cpp"):
        # In this model all inputs and all sums fit int. The only
        # possible loss is the conversion on assignment to an 8-bit cell.
        for delta in (-13, -2, 3, 27):
            for start in (0, 10, 128, 246, 255):
                expr = "width " + ("+=" if delta>0 else "-=") + " " + str(abs(delta))
                body = "// 尺寸\nvoid adjust(unsigned char width) { "+expr+"; }\n"
                full = start + delta
                key = len(queries)
                param = dict(_location(body, "width"), lower=str(start), upper=str(start))
                queries.append(dict(id=key, file=f"width{key}.{ext}", source=body, span=_location(body, expr),
                                    anchor="store-"+ext, fact="native_updates",
                                    contract=dict(model="i32-l64-ll64",inputs=[param])))
                labels.append(dict(id=key,cwe=681,changed=not 0<=full<=255,original=full,result=full%256))
    return queries, labels


def population(queries):
    # Several supplied domains can refer to the same declaration. Scan
    # the source once. Count the distinct source observations separately.
    result = {}
    for q in queries:
        ext = q["file"].rsplit(".",1)[1]
        identifier = _sha(_json([ext,q["source"]]))
        filename = "input"+identifier[:12]+"."+ext
        candidate = (identifier,q["source"],[[q["anchor"],q["span"]["start"],q["span"]["end"]]])
        _check(result.setdefault(filename,candidate)==candidate, "duplicate input identity")
    return result


def manifest():
    q,y = freeze()
    bodies = {(r["file"].rsplit(".",1)[1],r["source"]) for r in q}
    contracts = {(r["file"].rsplit(".",1)[1],r["source"],_sha(_json(r["contract"]))) for r in q}
    _check(len(contracts)==len(q) and len(bodies)==len(population(q)), "unexpected duplicate")
    return dict(inputs=_sha(_json(q)), labels=_sha(_json(y)), cases=len(q), sources=len(bodies),
                texts=len({r["source"] for r in q}),
                anchors=classroom_positions.inventory(population(q),SELECTORS),
                polarities=Counter("changed" if r["changed"] else "preserved" for r in y))


def predict(queries, *, reverse=False):
    from jstring import Inspector
    out = []
    for q in reversed(queries) if reverse else queries:
        view = Inspector({q["file"]:q["source"]})
        r = view.assess(q["file"],**q["span"],fact=q["fact"],contract=q["contract"])
        out.append(dict(id=q["id"],report=r))
    return sorted(out,key=lambda x:x["id"])


def grade(q,y,row):
    _check(q["id"]==y["id"]==row["id"], "different observation")
    r = row["report"]
    _check(r["file"]==q["file"] and r["byteOffset"]==q["span"], "selection mismatch")
    a = r["facts"][q["fact"]]
    if not a["complete"]:
        _check(a["reasons"], "missing rejection reason")
        return "unknown", None
    _check(not a["reasons"] and a["assumptions"], "unqualified answer")
    if y["cwe"] == 192:
        op, = a["operations"]
        val,zero = op["operands"]
        valid = (a["value"]==y["result"] and a["mathValue"]==str(y["original"]) and
                 op["site"]["byteOffset"]==q["span"] and op["operator"]==y["op"] and
                 val==dict(value=y["original"],conversion="ToInt32",converted=y["result"]) and
                 zero==dict(value=0,conversion="ToInt32",converted=0))
        actual = {"changed":True,"preserved":False}.get(a["comparison"]["effect"])
    else:
        def point(value):
            return dict(lower=str(value),upper=str(value))
        p = q["contract"]["inputs"][0]
        valid = (a["before"]==point(p["lower"]) and a["stored"]==point(y["result"]) and
                 a["mathematical"]==a["operation"]==point(y["original"]) and
                 a["storageBits"]==8 and a["arithmeticPreservation"]=="all" and
                 a["declaration"]["byteOffset"]==dict(start=p["start"],end=p["end"]) and
                 a["target"]["byteOffset"]==dict(start=q["span"]["start"],end=q["span"]["start"]+5))
        actual = {"none":True,"all":False}.get(a["storagePreservation"])
    if not valid or actual is not y["changed"]:
        return "wrong", actual
    return "conditional", actual
