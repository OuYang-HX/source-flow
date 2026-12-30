"""Private preregistration. Hand-written mathematical laws only. Never execute the target text."""
from __future__ import annotations

from itertools import product
from pathlib import Path
from hashlib import sha256
import json
import re


LANGUAGES = ("java","c","cpp","go","rust","python","javascript","typescript","tsx","arkts")
EXT = dict(java="java",c="c",cpp="cpp",go="go",rust="rs",python="py",javascript="js",
           typescript="ts",tsx="tsx",arkts="ets")
NUM, LOG = "integer","boolean"
EXACT, OPEN, BAD = "exact","unsupported","invalid-request"
TAG = re.compile(r"«([a-z0-9]+):|»")


def locate(marked):
    """Strip explicit author labels and compute source byte positions without a parser."""
    stack, where, raw, offset = [],{},bytearray(),0
    for match in TAG.finditer(marked):
        raw.extend(marked[offset:match.start()].encode())
        if match[1]:
            stack.append((match[1],len(raw),1+raw.count(b"\n")))
        else:
            label, start, line = stack.pop()
            assert label not in where and start < len(raw)
            where[label] = dict(line=line,byteOffset=dict(start=start,end=len(raw)))
        offset = match.end()
    raw.extend(marked[offset:].encode())
    source=raw.decode()
    assert not stack and not any(c in source for c in "«»")
    return source, where


def truth(points, labels, sql, where):
    assert 1<=len(points)<=256 and len(points)==len(labels)
    names=("true","false","unknown") if sql else ("true","false")
    assert set(labels)<=set(names)
    answer=dict(inputs=len(points),counts={})
    for name in names:
        answer["counts"][name]=labels.count(name)
        answer[name+"Bits"]="".join("1" if state==name else "0" for state in labels)
        answer[name+"Witness"]=list(points[labels.index(name)]) if name in labels else None
    answer["verdict"]="mixed" if len(set(labels))>1 else "always-"+labels[0]
    if sql:
        answer["passed"]=labels.count("true") if where else None
    return answer


def proc(lang, tag, forms, rule, contexts, *, flags="", tail=False):
    script=lang in {"javascript","typescript","tsx","arkts"}
    expr=forms if isinstance(forms,str) else forms[lang]
    if script:
        expr=expr.replace("==","===").replace("!=","!==")
    if lang=="python":
        expr=expr.replace(" && "," and ").replace(" || "," or ").replace("!(","not (")
    decls=[]
    for symbol in rule[0]:
        boolean=symbol in flags
        key="«"+symbol+":"+symbol+"»"
        if lang in ("java","c","cpp"):
            typ={"java":"boolean","c":"_Bool","cpp":"bool"}[lang] if boolean else "int"
            decl=typ+" "+key
        elif lang=="go":
            decl=key+(" bool" if boolean else " int")
        elif lang=="rust":
            decl=key+(": bool" if boolean else ": i32")
        elif lang=="python":
            decl=key+(": bool" if boolean else ": int")
        elif lang=="javascript":
            assert not boolean
            decl=key
        else:
            decl=key+(": boolean" if boolean else ": number")
        decls.append(decl)
    args=", ".join(decls)
    start="// 画布 · 负坐标\n"
    if lang=="java":
        start+="class Sheet {\n   "
        func="static boolean visible("+args+") { return "+expr+"; }"
    elif lang=="c":
        func="_Bool visible("+args+") { return "+expr+"; }"
    elif lang=="cpp":
        func="bool visible("+args+") { return "+expr+"; }"
    elif lang=="rust":
        func="fn visible("+args+") -> bool { "+(expr if tail else "return "+expr+";")+" }"
    elif lang=="go":
        start+="package ink\n"
        func="func visible("+args+") bool { return "+expr+" }"
    elif lang=="python":
        start="# 画布 · 负坐标\n"
        func="def visible("+args+"):\n    return "+expr
    elif script:
        result="" if lang=="javascript" else ": boolean"
        func="function visible("+args+")"+result+" { return "+expr+"; }"
    else:
        raise ValueError(lang)
    source,positions=locate(start+"«pick:"+func+"»"+("\n}" if lang=="java" else "")+"\n")
    rows=[]
    for policy,axes in contexts:
        intervals=[list(p) for p in axes]
        request=dict(intervals=intervals)
        expected=None
        if policy==EXACT:
            points=list(product(*(range(a,b+1) for a,b in intervals)))
            labels=["true" if rule[1](*v) else "false" for v in points]
            expected=truth(points,labels,False,False)
            expected["parameters"]=[dict(index=i,declaration=positions[name],
                                         sort=LOG if name in flags else NUM,interval=intervals[i])
                                    for i,name in enumerate(rule[0])]
        rows.append(dict(contract=request,policy=policy,expected=expected))
    return dict(lang=lang,family=tag,file="Sheet."+EXT[lang],source=source,
                selection=positions["pick"],contexts=rows)


def cases(lang):
    def case(tag, forms, names, rule, *contexts, **kw):
        return proc(lang,tag,forms,(names,rule),contexts,**kw)
    maxval=32767 if lang in {"c","cpp"} else 2147483647
    threshold=182 if maxval==32767 else 46341
    assert (threshold-1)**2 <= maxval < threshold**2
    def good(*axes): return EXACT,axes
    def open_case(*axes): return OPEN,axes
    def bad(*axes): return BAD,axes
    yield case("distance","(u - v < 0) && (v - u <= 3)","uv",lambda a,b:b-a in {1,2,3},
               good((-3,2),(0,2)),good((1,1),(2,2)),good((1,2),(-2,-1)),good((-4,-2),(-2,-1)))
    yield case("opposite","!((u + v < -1) || ((u - v) * (u - v) > 4))","uv",
               lambda a,b:a+b>=-1 and abs(a-b)<=2,
               good((-4,3),(-3,4)),good((-3,-2),(-3,-2)),good((0,0),(0,1)),tail=True)
    yield case("joined-reads","u * (v - w) == u * v - u * w","uvw",lambda a,b,c:True,
               good((-2,1),(-3,1),(-1,1)),good((-7,-7),(2,2),(5,5)))
    yield case("signs","((u < 0) != (v < 0)) && (w == -w)","uvw",
               lambda a,b,c:min(a,b)<0<=max(a,b) and c==0,
               good((-2,1),(-1,2),(-1,1)),good((0,1),(-3,-2),(0,0)),good((-4,-1),(-3,-1),(0,0)))
    flag="b" if lang!="javascript" else "(b != 0)"
    flags="b" if lang!="javascript" else ""
    yield case("explicit-flag",f"({flag} && (x < 0)) || ((!({flag})) && (x >= 0))","bx",
               lambda b,x:int(x<0)==b,
               good((0,1),(-3,2)),good((1,1),(-2,-1)),good((0,0),(-2,-1)),
               good((0,0),(0,2)),flags=flags)
    if lang not in {"rust","go"}:
        choice=f"(({flag}) ? x : -x) < 0" if lang!="python" else "(x if b else -x) < 0"
        yield case("conditional",choice,"bx",lambda b,x:x*(2*b-1)<0,
                   good((0,1),(-4,3)),good((1,1),(-5,-1)),good((0,0),(-4,-2)),flags=flags)
    k=threshold
    yield case("skip-overflow",f"(x <= -{k}) || (x * x < 0)","x",lambda x:x<=-k,
               good((-k,-k+3)),good((-k-1,-k)),good((-k+1,-k+3)))
    yield case("demand-overflow",f"(x >= -{k}) && (x * x > 0)","x",
               lambda x:x>=-k and x!=0,
               good((-k+1,-k+3)),open_case((-k,-k+2)),good((-k-2,-k-1)),good((-2,2)))
    yield case("negative-edge","-(x - 1) < 0","x",lambda x:x>1,
               good((-maxval+1,-maxval+2)),open_case((-maxval,-maxval+1)),good((0,3)))
    yield case("joint-box","(w < x) && (y < z) && (x + y >= w + z)","wxyz",
               lambda w,x,y,z:0<z-y<=x-w,
               good(*[(-2,1)]*4),bad((-2,2),*[(-2,1)]*3),good((0,0),(1,1),(0,0),(1,1)))
    numeric = good if lang in {"c","cpp"} else open_case
    yield case("numeric-logic","x && y","xy",lambda x,y:x*y!=0,
               numeric((-2,2),(-1,1)),numeric((-1,-1),(1,2)))
    yield case("skipped-unbound","(x != x) && (outside > 0)","x",None,open_case((-3,-1)))
    yield case("constant-range",f"(x == x) || ({maxval} + 1 > 0)","x",None,open_case((0,1)))
    yield case("division","x / 2 < 0","x",None,open_case((-3,3)))
    yield case("interval-shape","x < 0","x",lambda x:x<0,
               good((-1,1)),bad((2,-1)),bad((0,1),(0,1)),bad((maxval,maxval+1)),good((0,0)))


# SQL uses fixed three-valued truth tables. NULL is represented only by None in the input.
T,F,U = "true","false","unknown"
NOT={T:F,F:T,U:U}
AND={T:{T:T,F:F,U:U},F:{T:F,F:F,U:F},U:{T:U,F:F,U:U}}
OR={T:{T:T,F:T,U:T},F:{T:T,F:F,U:U},U:{T:T,F:U,U:U}}


def bit(x):
    return T if x else F


def eq(a,b):
    return U if a is None or b is None else bit(a==b)


def lt(a,b):
    return U if a is None or b is None else bit(a<b)


def between(x,lo,hi):
    return AND[NOT[lt(x,lo)]][NOT[lt(hi,x)]]


def member(x,*seq):
    state=F
    for other in seq:
        state=OR[state][eq(x,other)]
    return state


def sql(tag, predicate, rule, *contexts, mode="clause", source="swatch", select="1"):
    head="-- 画板 · 色阶\nSELECT "
    if mode=="projection":
        text=head+"«pick:"+predicate+"» FROM "+source+";\n"
    else:
        expr="«pick:WHERE "+predicate+"»" if mode=="clause" else "WHERE «pick:"+predicate+"»"
        text=head+select+" FROM "+source+"\n"+expr+";\n"
    code,positions=locate(text)
    rows=[]
    for policy, axes in contexts:
        columns=[]
        proofs=[]
        for i,(label,values) in enumerate(axes):
            pos=positions[label]
            columns.append(dict(**pos["byteOffset"],values=list(values)))
            proofs.append(dict(index=i,reference=pos,sort="integer",values=list(values)))
        expected=None
        if policy==EXACT:
            points=list(product(*(v for _,v in axes)))
            labels=[rule(**{k:value for (k,v),value in zip(axes,point,strict=True)}) for point in points]
            expected=truth(points,labels,True,mode!="projection")
            expected["columns"]=proofs
        rows.append(dict(contract=dict(columns=columns),policy=policy,expected=expected))
    return dict(lang="sql",family=tag,file="Canvas.sql",source=code,
                selection=positions["pick"],contexts=rows)


def queries():
    def good(**axes): return EXACT,list(axes.items())
    def unsupported(**axes): return OPEN,list(axes.items())
    def bad(**axes): return BAD,list(axes.items())
    n=None
    values=(n,-2,1,0)
    yield sql("negative-interval","«x:tint» BETWEEN -3 AND -1",lambda x:between(x,-3,-1),
              good(x=(-1,n,0,-2,-4)),good(x=(n,)),good(x=(-1,-2)),good(x=(4,0)))
    yield sql("one-null-bound","«x:level» BETWEEN 0 AND NULL",lambda x:between(x,0,n),
              good(x=values),good(x=(0,3)),good(x=(-2,-1)),mode="condition")
    yield sql("inverted-bound","«x:level» NOT BETWEEN 2 AND -1",lambda x:NOT[between(x,2,-1)],
              good(x=values),good(x=(1,-1)),mode="condition")
    yield sql("negative-members","«x:tint» IN (-2, 0, -2, NULL)",lambda x:member(x,-2,0,-2,n),
              good(x=values), good(x=(3,4,n)),good(x=(0,)),mode="condition")
    yield sql("negative-members-negated","«x:tint» NOT IN (-2, 0, -2, NULL)",
              lambda x:NOT[member(x,-2,0,-2,n)],good(x=values),good(x=(n,2)),good(x=(-2,0)))
    yield sql("matching-rows","«x:tint» IN («y:lefttone», «z:righttone»)",
              lambda x,y,z:member(x,y,z),
              good(x=values,y=(n,0,2),z=(n,1)),good(z=(1,n),x=values,y=(0,2,n)))
    yield sql("ordered-domains","«x:tint» < «y:margin» AND (margin IS NOT NULL OR tint IS NULL)",
              lambda x,y:AND[lt(x,y)][bit(y is not n or x is n)],
              good(x=values,y=(0,n,-3,1)),good(y=(1,0,-3,n),x=(0,1,-2,n)),mode="condition")
    yield sql("disjointness","«x:shade» IS DISTINCT FROM «y:base»",lambda x,y:bit(x!=y),
              good(y=values,x=values),good(x=(n,),y=(n,)),mode="condition")
    yield sql("nullable-equality","«x:shade» IS NOT DISTINCT FROM «y:base»",lambda x,y:bit(x==y),
              good(x=values,y=values),good(y=(n,),x=(1,)),mode="projection")
    yield sql("nullable-test","«x:shade» IS NOT NULL AND shade = -2",
              lambda x:AND[bit(x is not n)][eq(x,-2)],good(x=values),good(x=(n,)))
    yield sql("self-association","«x:tone» = tone OR tone <> tone",
              lambda x:U if x is n else T, good(x=(0,1,n)),good(x=(n,)),good(x=(1,2)))
    yield sql("unquoted-fold","p.«x:Edge» = edge",lambda x:eq(x,x),good(x=values),
              good(x=(1,n)),source="swatch AS p")
    yield sql("quoted-pair",'p.«x:"Ink"» <> p.«y:ink»',lambda x,y:NOT[eq(x,y)],
              good(x=values,y=(n,1,0)),good(y=(1,n),x=(n,1)),source="swatch AS p",mode="condition")
    yield sql("utf8-reference",'p.«x:"色阶"» >= -1',lambda x:NOT[lt(x,-1)],
              good(x=values),good(x=(n,-1,1)),source="swatch AS p")
    yield sql("only-unknown","«x:shade» = NULL",lambda x:U,
              good(x=values),good(x=(n,)),mode="projection")
    yield sql("tests-unknown","(«x:level» > 0) IS UNKNOWN",lambda x:bit(x is n),
              good(x=values),good(x=(n,)),mode="condition")
    yield sql("tests-not-true","(«x:mark» = «y:shade») IS NOT TRUE",
              lambda x,y:bit(eq(x,y)!=T),good(x=values,y=values),mode="projection")
    yield sql("tests-false","(«x:shade» < 0) IS FALSE",lambda x:bit(lt(x,0)==F),
              good(x=values),good(x=(n,)),mode="projection")
    yield sql("parenthesized-not","NOT («x:width» < 0 OR «y:edge» IS NULL)",
              lambda x,y:NOT[OR[lt(x,0)][bit(y is n)]],good(y=values,x=values),good(x=(n,),y=(n,)))
    yield sql("precedence","«x:px» = 0 OR «y:py» = 1 AND «z:weight» <> -1",
              lambda x,y,z:OR[eq(x,0)][AND[eq(y,1)][NOT[eq(z,-1)]]],
              good(z=(1,-1,n),x=values,y=values),good(y=(n,),z=(-1,),x=(n,0)))
    yield sql("ands-unknown","«x:px» < 0 AND «y:py» > 0",lambda x,y:AND[lt(x,0)][lt(0,y)],
              good(x=values,y=values),good(y=values,x=(n,)),mode="condition")
    yield sql("ors-unknown","«x:px» < 0 OR «y:py» > 0",lambda x,y:OR[lt(x,0)][lt(0,y)],
              good(x=values,y=values),good(y=values,x=(n,)),mode="condition")
    yield sql("boundary-domain","«x:weight» >= -32767 AND weight <= 32767",
              lambda x:U if x is n else T,good(x=(32767,-32767,n)),bad(x=(-32768,0)),good(x=(n,)))
    yield sql("full-box","«x:px» < «y:py» AND («z:glow» IS NULL OR «w:tint» <> 1)",
              lambda x,y,z,w:AND[lt(x,y)][OR[bit(z is n)][NOT[eq(w,1)]]],
              good(x=values,y=values,z=values,w=values),
              bad(x=values+(4,),y=values,z=values,w=values),
              good(z=(0,n),w=(1,n),x=(0,n),y=(1,0)))
    for count in (64,65):
        listing=", ".join(str(x) for x in range(count))
        opts=good if count==64 else unsupported
        yield sql("membership-cap-"+str(count),"«x:px» IN ("+listing+")",
                  lambda x:U if x is n else bit(0<=x<count),opts(x=(63,n,0,64)))
    yield sql("incomplete-binding","«x:px» = «y:py»",lambda x,y:eq(x,y),
              good(x=values,y=values),unsupported(x=values),good(y=(1,n),x=(n,1)))
    yield sql("repeated-binding","«x:px» = «y:PX»",lambda x:eq(x,x),
              good(x=values),bad(x=values,y=values),good(x=(0,n)))
    yield sql("domain-shape","«x:shade» < -1",lambda x:lt(x,-1),good(x=values),
              bad(x=(1,1)),bad(x=(n,n)),bad(x=()),good(x=(n,3)))
    yield sql("outside-predicate","«x:px» >= 0",lambda x:NOT[lt(x,0)],
              good(x=values),unsupported(a=values),good(x=(0,1)),select="«a:px»")
    yield sql("wrong-owner","other.«x:px» = 2",None,unsupported(x=values),source="swatch AS p")
    yield sql("bare-number","«x:px»",None,unsupported(x=values))
    yield sql("unsupported-math","«x:px» + 1 >= 2",None,unsupported(x=values))
    yield sql("unsupported-skipped","TRUE OR («x:px» + 1 = 0)",None,unsupported(x=values))
    yield sql("outside-type","«x:px» = 'blue'",None,unsupported(x=values),mode="condition")
    yield sql("out-of-bound-literal","«x:px» < 32768",None,unsupported(x=values))
    yield sql("ordinary-function","abs(«x:px») = 2",None,unsupported(x=values))


def inventory(group):
    if group=="portable":
        data=[sample for lang in LANGUAGES for sample in cases(lang)]
    else:
        assert group=="sql"
        data=list(queries())
    for n,row in enumerate(data):
        row["id"]=group+f"-{n+1:03}"
        for i,ctx in enumerate(row["contexts"]):
            ctx["id"]=row["id"]+f"/{i+1}"
    return data


if __name__=="__main__":
    for group in ("portable","sql"):
        data=inventory(group)
        b=json.dumps(data,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
        path=Path("evaluation/quality/predicate_transfer_"+group+".json")
        with path.open("xb") as out:
            out.write(b)
        print(group,len(data),sum(len(row["contexts"]) for row in data),sha256(b).hexdigest())
