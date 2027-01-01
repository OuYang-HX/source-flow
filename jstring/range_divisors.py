"""Reachability of a zero right operand without evaluating a quotient."""
from .predicates import parts
from .range_program import need
from .structure import position


def _op(lang,token):
    return token in ("/","%") or lang=="python" and token=="//"


def bind(lower,node,execution):
    tokens = parts(node)
    need(node.type in ("binary_operator","binary_expression") and len(tokens)==3,
         "expected a complete division or remainder expression")
    left,op,right = tokens
    need(_op(lower.lang,op.type),"expected a divisor or remainder operand")
    lower.operands[node] = (left,right)
    info = dict(operator=op.type,leftSite=position(left),operatorSite=position(op),rightSite=position(right))
    return dict(execution,minAllowed=0,maxAllowed=0),info


def verify(f,path,lang,execution):
    from .review_observations import _point
    left,op,right = f["leftSite"],f["operatorSite"],f["rightSite"]
    need(_op(lang,f["operator"]) and all(_point(point,path) for point in (left,op,right)))
    site = f["site"]["byteOffset"]
    a,b,c = [p["byteOffset"] for p in (left,op,right)]
    need(a["start"]==site["start"] and a["end"]<=b["start"] and b["end"]<=c["start"]
         and c["end"]==site["end"] and b["end"]-b["start"]==len(f["operator"]))
    return dict(execution,minAllowed=0,maxAllowed=0)


def classify(result):
    """Find the first exact affine zero per ordered slice without scanning input values."""
    zero = result["reached"]-result["below"]-result["above"]
    witness = None
    for piece in result["pieces"]:
        lo,hi,m,n = piece[-4:]
        if m==0:
            if n!=0:
                continue
            x = lo
        else:
            x,rem = divmod(-n,m)
            if rem or not lo<=x<=hi:
                continue
        witness = dict(input=x)
        if len(piece)==5:
            witness["route"] = piece[0]
        break
    need((witness is None)==(zero==0),"inconsistent zero partition")
    return dict(result,zero=zero,firstZero=witness,comparison="present" if zero else "absent")
