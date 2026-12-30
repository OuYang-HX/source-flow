"""JLS 21 primitive-only, independent, deterministic once the private draw is fixed.
No target parser, reflection, evaluation, compilation or Java process is used.
"""
from __future__ import annotations
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from hashlib import sha256
from collections import Counter
import json
import random

B,S,C,I,L="byte short char int long".split()
T=(B,S,C,I,L)
SMALL=(B,S,C)
BITS={B:8,S:16,C:16,I:32,L:64}
# Java 21 sections 4.10.1 and 5.1.2. Include the identity conversion.
W={B:(B,S,I,L),S:(S,I,L),C:(C,I,L),I:(I,L),L:(L,)}
# A second independent applicability check via immediate supertypes.
PARENT={B:S,S:I,C:I,I:L}
FAMILIES=("pair","representable","not-representable","local-constness",
          "unary-binary","shift","conversion","nested","widen-only","two-input")
UNKNOWN=("absent-owner","absent-operand-type","no-applicable","incomparable",
         "missing-constant-declaration","arity")
MODE=("literal","known-local","entry-choice","assigned-choice")
LAYOUT=("same","peer","package")

def encoded(x):
    return (json.dumps(x,ensure_ascii=True,allow_nan=False,sort_keys=True,separators=(",",":"))+"\n").encode()

def domain(t):
    return (0, 65535) if t==C else (-2**(BITS[t]-1),2**(BITS[t]-1)-1)

def wrap(v,t):
    lo,hi=domain(t)
    r=(v-lo)%(hi-lo+1)+lo
    low=v&((1<<BITS[t])-1)
    check=low-(1<<BITS[t]) if t!=C and low>hi else low
    assert r==check and lo<=r<=hi
    return r

def converts(a,b):
    dest=a
    while dest!=b and dest in PARENT:
        dest=PARENT[dest]
    assert (dest==b)==(b in W[a])
    return b in W[a]

def select(types,signatures):
    def applies(x,y):
        return len(x)==len(y) and all(converts(s,t) for s,t in zip(x,y))
    candidates=[sig for sig in signatures if applies(types,sig)]
    most=[a for a in candidates if all(applies(a,b) for b in candidates)]
    # Each primitive defines a single chain. A least element takes every
    # coordinate's nearest available type. If the tuple is absent it is ambiguous.
    if candidates:
        best=tuple(min(parts,key=W[t].index) for t,parts in zip(types,zip(*candidates)))
        assert most==([best] if best in candidates else [])
    assert len(most)<=1
    return most[0] if most else None

@dataclass(frozen=True)
class Term:
    code:str
    kind:str
    rows:tuple
    constant:bool=True
    def __post_init__(self):
        assert self.kind in T
        assert self.rows and all(wrap(v,self.kind)==v for v in self.rows)
        if self.constant:assert len(set(self.rows))==1

@dataclass(frozen=True)
class Choice:
    code:str
    rows:tuple
    constant:bool

def unary(op,a):
    t=L if a.kind==L else I
    def value(v):
        return v if op=="+" else -v if op=="-" else ~v
    return Term("("+op+"("+a.code+"))",t,tuple(wrap(value(v),t) for v in a.rows),a.constant)

def cast(t,a):
    return Term("("+t+")("+a.code+")",t,tuple(wrap(v,t) for v in a.rows),a.constant)

def binary(op,a,b):
    assert op in ("+","-","*","<<","&","^")
    t=L if (a.kind==L or (op!="<<" and b.kind==L)) else I
    def value(u,v):
        if op=="+": return u+v
        if op=="-": return u-v
        if op=="*": return u*v
        if op=="&": return u&v
        if op=="^": return u^v
        return u<<(v%(64 if t==L else 32))
    return Term("("+a.code+" "+op+" "+b.code+")",t,
                tuple(wrap(value(u,v),t) for u,v in zip(a.rows,b.rows,strict=True)),
                a.constant and b.constant)

def conditional(test,a,b):
    # Numeric conditionals are standalone under 15.25. Both arms take
    # part in the compile-time type even with a constant selector.
    x,y=a.kind,b.kind
    if x==y:
        t=x
    elif {x,y}=={B,S}:
        t=S
    elif x in SMALL and y==I and b.constant and wrap(b.rows[0],x)==b.rows[0]:
        t=x
    elif y in SMALL and x==I and a.constant and wrap(a.rows[0],y)==a.rows[0]:
        t=y
    else:
        t=L if L in (x,y) else I
    # Independent table with the explicit int-constant exceptions.
    table=((B,S,I,I,L),(S,S,I,I,L),(I,I,C,I,L),(I,I,I,I,L),(L,L,L,L,L))
    check=table[T.index(x)][T.index(y)]
    for one,other in ((a,b),(b,a)):
        if other.kind in SMALL and one.kind==I and one.constant:
            lo,hi=domain(other.kind)
            if lo<=one.rows[0]<=hi:check=other.kind
    assert t==check
    result=tuple(u if flag else v for flag,u,v in zip(test.rows,a.rows,b.rows,strict=True))
    return Term("("+test.code+" ? "+a.code+" : "+b.code+")",t,result,
                a.constant and b.constant and test.constant)

def location(files,file,s,within=None):
    raw=files[file].encode()
    text=(within or s).encode()
    assert raw.count(text)==1
    lo=raw.index(text)+text.index(s.encode())
    return dict(file=file,line=raw[:lo].count(b"\n")+1,byteOffset=dict(start=lo,end=lo+len(s.encode())))

@dataclass(frozen=True)
class TypedOnly:
    """An unrestricted integral parameter. No numeric representatives are sampled."""
    code:str
    kind:str

class Lesson:
    def __init__(self,r,mode):
        self.r=r
        self.mode=mode
        self.params=[]
        self.lines=[]
        self.choose=r.choice
        fixed=self.choose((True,False))
        if mode=="literal":
            self.flag=Choice(str(fixed).lower(),(fixed,),True)
        elif mode=="known-local":
            self.lines=["boolean tint = "+str(fixed).lower()+";"]
            self.flag=Choice("tint",(fixed,),False)
        elif mode=="entry-choice":
            self.params=["boolean tint"]
            self.flag=Choice("tint",(False,True),False)
        else:
            self.params=["boolean mirror"]
            self.lines=["boolean tint = !mirror;"]
            self.flag=Choice("tint",(True,False),False)
        self.n=len(self.flag.rows)

    def num(self,v,t=I):
        code=str(v)+("L" if t==L else "")
        if v<0:code="("+code+")"
        seed=Term(code,L if t==L else I,(v,)*self.n)
        return cast(t,seed) if t in SMALL else seed

    def val(self,t):
        return self.num(self.r.randint(17,101),t)

    def pair(self,a,b):
        if self.r.randrange(2):a,b=b,a
        return conditional(self.flag,a,b)

    def expr(self,topic,i):
        low=SMALL[i%3]
        a=self.val(low)
        j=self.r.randint(8,73)
        if topic=="pair":
            left,right=((B,S),(B,C),(C,S),(B,B),(C,C),(S,S))[i%6]
            return self.pair(self.val(left),self.val(right))
        if topic in ("representable","not-representable","local-constness"):
            lo,hi=domain(low)
            outer=self.choose((lo,hi))
            if topic=="not-representable":outer+=self.choose((1,3,7))*(-1 if outer==lo else 1)
            folded=binary("-",self.num(outer+j),self.num(j))
            if topic=="local-constness":
                const=bool((i//3)%2)
                self.lines.append(("final " if const else "")+"int border = "+folded.code+";")
                folded=Term("border",I,folded.rows,const)
            return self.pair(a,folded)
        if topic=="unary-binary":
            x=self.pair(a,self.val(low))
            if i%2:return unary(self.choose(("+","-","~")),x)
            return binary(self.choose(("+","-","*","^","&")),x,self.val((S,L,I)[(i//2)%3]))
        if topic=="shift":
            x=self.pair(a,self.val(low))
            return binary("<<",cast(L,x) if i%2 else x,self.num(self.r.randint(1,6),L if i%2==0 else I))
        if topic=="conversion":
            wide=binary("*",self.pair(self.val(S),self.val(C)),self.num(self.r.randint(2501,9901),L))
            return cast(low,wide)
        if topic=="nested":
            other=Choice("!("+self.flag.code+")",tuple(not v for v in self.flag.rows),self.flag.constant)
            inside=conditional(other,a,self.num(j))
            return self.pair(inside,self.val((S,C,B)[i%3]))
        if topic=="widen-only":
            return self.pair(self.val((B,S,C,I)[i%4]),self.num(j))
        if topic=="two-input":return self.pair(self.val(B),self.val(S))
        raise AssertionError(topic)

    def paint(self,topic,i,shape,regime):
        if topic=="typed-entry":
            assert regime=="tag"
            low=SMALL[i%3]
            self.params.append(low+" brush")
            case=(i//3)%4
            if case==0:
                # The other arm is representable and the parameter is not constant.
                term=TypedOnly("("+self.flag.code+" ? brush : "+self.num(self.r.randint(9,77)).code+")",low)
            elif case==1:
                self.params.append("int guide")
                term=TypedOnly("("+self.flag.code+" ? brush : guide)",I)
            elif case==2:
                self.params.append("long guide")
                term=TypedOnly("(brush + guide)",L)
            else:
                self.params.append("int guide")
                term=TypedOnly("("+low+")(brush + guide)",low)
            exprs=[term]
            types=(term.kind,)
            signatures=[(t,) for t in T]
            expected=select(types,signatures)
            assert expected==types
        elif topic in FAMILIES:
            exprs=[self.expr(topic,i)]
            if topic=="two-input":exprs.append(self.pair(self.val(C),self.num(self.r.randint(21,92))))
            types=tuple(e.kind for e in exprs)
            if len(types)==2:
                signatures=[(S,C),(S,I),(I,C),(I,L),(L,I)]
            elif topic=="widen-only":
                choices=[t for t in T if t!=types[0]]
                signatures=[(t,) for t in choices]
            else:
                signatures=[(t,) for t in T]
            expected=select(types,signatures)
            assert expected is not None
        else:
            fallback=self.pair(self.val(B),self.num(self.r.randint(23,87)))
            exprs=[fallback]
            types=(fallback.kind,)
            signatures=[(t,) for t in T]
            if topic=="no-applicable":
                exprs=[binary("+",self.val(B),self.val(S))]
                signatures=[(B,),(C,),(S,)]
                types=(I,)
            if topic=="incomparable":
                exprs=[fallback,self.val(B)]
                signatures=[(B,I),(I,B),(L,L)]
                types=(B,B)
            if topic=="arity":
                exprs=[fallback,self.val(B)]
                types=(B,B)
            if topic in ("arity","no-applicable","incomparable"):
                assert select(types,signatures) is None
            expected=None

        r=self.r
        r.shuffle(signatures)
        api=self.choose(("Paint","Plate","Wheel","Stamp","Layer"))+str(r.randint(11,989))
        canvas=self.choose(("Canvas","Sheet","Draft","Panel","Paper"))+str(r.randint(11,989))
        method=self.choose(("tone","draw","grid","label","shade","brush"))+str(r.randint(3,97))
        remote=shape!="same"
        if not remote:api=canvas
        prefix="paper/" if shape=="package" else ""
        header=("package paper;\n" if prefix else "")+"// 课堂画板\n"
        main=prefix+canvas+".java"
        src=prefix+api+".java"
        tags=r.sample(range(1100,9701),len(signatures))
        declarations=[]
        by_sig={}
        for sig,tag in zip(signatures,tags,strict=True):
            formal=", ".join(t+" "+v for t,v in zip(sig,("hue","rim")))
            if regime=="tag":
                kind=self.choose((I,L))
                value=str(tag)+("L" if kind==L else "")
                returned=(tag,)*self.n
            else:
                kind=L if L in sig else I
                value="hue"+(" + rim" if len(sig)>1 else "")+" + "+str(tag)
                returned=tuple(wrap(sum(row)+tag,kind) for row in zip(*(x.rows for x in exprs),strict=True))
            stmt="return "+value+";"
            decl=f"static {kind} {method}({formal}) {{ {stmt} }}"
            declarations.append(decl)
            by_sig[sig]=(kind,value,decl,sorted(set(returned)))
        args=[a.code for a in exprs]
        if topic=="absent-operand-type":
            self.params.append("DrawingPalette missing")
            args=[f"({self.flag.code} ? {fallback.code} : missing.band)"]
        if topic=="missing-constant-declaration":
            args=[f"({self.flag.code} ? {fallback.code} : Swatch.offset)"]
        qualifier=api+"." if remote or self.r.randrange(2) else ""
        if topic=="absent-owner":qualifier="HiddenPalette."
        call=qualifier+method+"("+", ".join(args)+")"
        lines=[*self.lines,"return "+call+";"]
        caller="static long preview("+", ".join(self.params)+") {\n    "+"\n    ".join(lines)+"\n  }"
        def klass(label,items):
            return header+"class "+label+" {\n  "+"\n  ".join(items)+"\n}\n"
        if remote:
            files={main:klass(canvas,[caller]),src:klass(api,declarations)}
        else:
            files={main:klass(canvas,[*declarations,caller])}
        at=location(files,main,call)
        targets=[location(files,src,d) for d in declarations]
        if expected is not None:
            kind,value,decl,values=by_sig[expected]
            truth=dict(obligation="closed",signature=list(expected),types=list(types),storageType=kind,
                       values=values,lower=min(values),upper=max(values),target=location(files,src,decl),
                       returned=location(files,src,value,"return "+value+";"))
            assert truth["target"] in targets
        else:
            truth=dict(obligation="open")
        return dict(group="typed" if expected else "protected",topic=topic,mode=self.mode,layout=shape,
                    regime=regime,files=files,at=at,declarations=targets,truth=truth)

def suite(seed):
    r=random.Random(int.from_bytes(seed,"big"))
    out=[]
    for family in FAMILIES:
        for i,(mode,shape,regime) in enumerate(product(MODE,LAYOUT,("tag","value"))):
            out.append(Lesson(r,mode).paint(family,i,shape,regime))
    for i,(mode,shape,_) in enumerate(product(MODE,LAYOUT,range(2))):
        out.append(Lesson(r,mode).paint("typed-entry",i,shape,"tag"))
    for topic in UNKNOWN:
        for i,(mode,shape) in enumerate(product(MODE,LAYOUT)):
            out.append(Lesson(r,mode).paint(topic,i,shape,"tag"))
    r.shuffle(out)
    for row in out:
        row["id"]=sha256(encoded(row["files"])).hexdigest()[:20]
    assert len(out)==len({x["id"] for x in out})==336
    return out

# archived: if __name__=="__main__":
# archived:     root=Path(__file__).resolve().parent
# archived:     rows=suite((root/"seed.bin").read_bytes())
# archived:     (root/"holdout.jsonl").write_bytes(b"".join(encoded(item) for item in rows))
# archived:     print("all",len(rows),"closed/protected",dict(Counter(row["group"] for row in rows)))
