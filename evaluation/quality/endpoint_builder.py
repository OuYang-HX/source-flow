"""Independent, construction-time path labels for structural argument-source budgets.

All programs are inert UTF-8 teaching text. This file has no engine dependencies.
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

FILES = {"java":"Grid.java", "python":"grid.py", "javascript":"grid.js", "typescript":"grid.ts",
         "tsx":"grid.tsx", "arkts":"grid.ets", "go":"grid.go", "rust":"grid.rs", "c":"grid.c", "cpp":"grid.cpp"}
JS = {"javascript","typescript","tsx","arkts"}
NATIVE = {"c","cpp","go","rust"}
CAPS = dict(depth=6,functions=32,paths=64,sites=256,work=8192)
RAILS = {tag:"argument source " + word + " limit exceeded"
         for tag,word in {"sites":"evidence","functions":"function","depth":"depth","work":"work",
                          "paths":"path","unit":"unit","steps":"step"}.items()}


def pack(a):
    return (json.dumps(a,sort_keys=True,separators=(",",":"))+"\n").encode("ascii")


def digest(a):
    return sha256(pack(a)).hexdigest()


def tail(site,kind="literal",reason=None,**kw):
    terminal = dict(kind=kind,site=site,**kw)
    if kind == "literal": terminal["literalKind"]="integer"
    return dict(steps=[],terminal=terminal,complete=not reason,reasons=[reason] if reason else [])


def step(s,p):
    return dict(p,steps=[s,*p["steps"]])


def copy(read,definition,expr):
    return dict(kind="copy",read=read,definition=definition,expression=expr)


def link(site,formals,actuals,index):
    return dict(kind="parameter-argument",call=site,formal=formals[index],argument=actuals[index],index=index)


def weight(path):
    return (1+int("target" in path["terminal"]) +
            sum(3 if s["kind"] in {"parameter-argument","copy"} else 1 for s in path["steps"]))


class Draw:
    """Record every query and proof coordinate while writing, without a syntax search."""
    def __init__(self,lang,slot):
        self.lang = lang
        self.slot = slot
        self.file = FILES[lang]
        self.lines = 1
        self.offset = 0
        self.chunks = []
        self.unresolved = 0
        self.number = 1
        self.end = "" if lang=="python" else ";"
        self.put(("#" if lang=="python" else "//")+" 网格尺寸\n")
        if lang=="java": self.put("final class Grid {\n")
        elif lang=="go": self.put("package grid\n")

    def put(self,word):
        self.lines += word.count("\n")
        self.offset += len(word.encode("utf-8"))
        self.chunks.append(word)

    def mark(self):
        return self.lines,self.offset

    def span(self,start):
        return dict(file=self.file,line=start[0],byteOffset=dict(start=start[1],end=self.offset))

    def value(self,word):
        p=self.mark()
        self.put(word)
        return self.span(p)

    def start(self,name):
        self.put("\n")
        self.fn = self.mark()
        lang=self.lang
        lead={"java":"static int ","go":"func ","rust":"fn ","python":"def "}.get(
            lang,"function " if lang in JS else "int ")
        self.put(lead+name+"(")
        args=[]
        for i,key in enumerate(("row","width")):
            if i: self.put(", ")
            if lang in {"java","cpp","c"}: self.put("int ")
            args.append(self.value(key))
            if lang=="go": self.put(" int")
            elif lang=="rust": self.put(": i32")
            elif lang in JS-{"javascript"}: self.put(": number")
        self.put(")")
        if lang=="rust": self.put(" -> i32")
        elif lang=="go": self.put(" int")
        elif lang in JS-{"javascript"}: self.put(": number")
        self.put(":\n" if lang=="python" else " {\n")
        return args

    def finish(self):
        if self.lang!="python": self.put("}")
        fn=self.span(self.fn)
        self.put("\n")
        return fn

    def done(self):
        if self.lang=="java": self.put("}\n")
        return "".join(self.chunks)

    def endline(self):
        self.put(self.end+"\n")

    def invoke(self,name,items):
        start=self.mark()
        self.put(name+"(")
        actuals=[self.value(items[0])]
        self.put(", ")
        actuals.append(self.value(items[1]))
        self.put(")")
        return self.span(start),actuals

    def target(self,recursive=False,long=False):
        self.callee="extent"
        self.args=self.start(self.callee)
        self.paths=[]
        self.prefix=[]
        if long: self.put("    k = 1"+self.end+"\n" if self.lang=="python" else "    int k = 1;\n")
        if long:
            self.put(("    k = 2"+self.end+"\n")*930)
        self.put("    return ")
        if recursive:
            site,items=self.invoke(self.callee,["row","width"])
            self.read=items[self.slot]
            self.paths.append(step(link(site,self.args,items,self.slot),
                                tail(self.args[self.slot],"cycle","recursive caller dependency")))
        else:
            self.read=self.value(("row","width")[self.slot])
        self.endline()
        self.finish()
        self.formal=self.args[self.slot]

    def relay(self,index):
        new="stripe"+str(index)
        params=self.start(new)
        self.put("    return ")
        names=["row","width"]
        if index%2: names.reverse()
        site,items=self.invoke(self.callee,names)
        self.prefix.append(link(site,self.args,items,self.slot))
        self.slot=names.index(("row","width")[self.slot])
        self.endline()
        self.finish()
        self.callee,self.args=new,params

    def local(self,word,mode):
        self.put("    ")
        token={"c":"int ","cpp":"int ","java":"int ","rust":"let mut " if mode!="local" else "let ",
               "go":"var "}.get(self.lang,"let " if self.lang in JS else "")
        self.put(token)
        d1=self.value("shade")
        self.put(" = ")
        e1=self.value(word)
        self.endline()
        defs=[(d1,e1)]
        if mode!="local":
            is_loop=mode=="loop"
            head=("for" if self.lang=="go" else "while") if is_loop else "if"
            cond="row > 1" if self.lang in {"go","rust","python"} else "(row > 1)"
            self.put("    "+head+" "+cond+(":\n" if self.lang=="python" else " {\n"))
            self.put("        ")
            d2=self.value("shade")
            self.put(" = ")
            e2=self.value("28")
            self.endline()
            defs.append((d2,e2))
            if is_loop:
                self.put("        break")
                self.endline()
            if self.lang!="python": self.put("    }\n")
        return defs

    def group(self,modes):
        fn="tile"+str(self.number)
        self.number+=1
        params=self.start(fn)
        for i,mode in enumerate(modes):
            word=str(3+(self.number*3+i)%11)
            terms=None
            if mode in {"local","branch","loop"}:
                defs=self.local(word,mode)
                word="shade"
            elif mode=="open": word="row"
            elif mode=="unknown": word="4 * 9"
            elif mode=="operand": word="7 + 2"
            elif mode=="call": word="trim(6, 5)"
            elif mode=="missing":
                word="outside(8, 5)"
                self.unresolved+=1
            elif mode=="paren": word="("+word+")"
            else: assert mode=="literal"
            self.put("    "+("return " if i==len(modes)-1 else ""))
            words=["22","15"]
            words[self.slot]=word
            site,items=self.invoke(self.callee,words)
            self.endline()
            actual=items[self.slot]
            def inside(a,b):
                origin=actual["byteOffset"]["start"]
                return dict(actual,byteOffset=dict(start=origin+a,end=origin+b))
            if mode in {"local","branch","loop"}:
                terms=[step(copy(actual,d,e),tail(e)) for d,e in defs]
            elif mode=="open":
                terms=[tail(params[0],"open-parameter","no resolved caller in snapshot")]
            elif mode=="unknown":
                terms=[tail(actual,"unknown","unsupported expression source")]
            elif mode=="operand":
                terms=[step(dict(kind="operand",expression=actual,index=k),
                            tail(inside(x,x+1),"literal","expression operands only"))
                       for k,x in enumerate((0,4))]
            elif mode=="call":
                terms=[tail(actual,"opaque-call","call result not expanded",target=self.helper,resolution="bound")]
            elif mode=="missing":
                terms=[tail(actual,"opaque-call","unresolved call result",resolution="unresolved")]
            elif mode=="paren": terms=[tail(inside(1,len(word)-1))]
            else: terms=[tail(actual)]
            for item in terms:
                for record in reversed([*self.prefix,link(site,self.args,items,self.slot)]):
                    item=step(record,item)
                self.paths.append(item)
        self.finish()

    def deco(self):
        self.start("unattached")
        self.put("    return outside(2, 8)")
        self.endline()
        self.finish()
        self.unresolved+=1

    def helper_function(self):
        self.start("trim")
        self.put("    return row")
        self.endline()
        self.helper=self.finish()
        if self.lang=="python":
            self.helper["byteOffset"]["end"]-=1


def copy_chain(lang,n):
    w=Draw(lang,1)
    w.target()
    w.start("palette")
    previous=None
    captures=[]
    for i in range(n):
        w.put("    "+{"java":"int ","python":"","typescript":"let "}[lang])
        name="swatch"+str(i)
        d=w.value(name)
        w.put(" = ")
        e=w.value(previous or "8")
        w.endline()
        captures.append((d,e))
        previous=name
    w.put("    return ")
    site,actual=w.invoke(w.callee,["9",previous])
    w.endline()
    w.finish()
    path=tail(captures[0][1])
    for j,(d,e) in enumerate(captures):
        read=actual[1] if j+1==n else captures[j+1][1]
        path=step(copy(read,d,e),path)
    path=step(link(site,w.args,actual,1),path)
    fitting=n+1<=48
    q=dict(file=w.file,id=lang+"/swatches-"+str(n),lang=lang,source=w.done(),query=w.formal,
           alternate=w.read,limits={},profile=False)
    truth=dict(status="full" if fitting else "cut",family="steps",allPaths=[path],prefix=int(fitting),
               cuts=[] if fitting else [RAILS["steps"]],unresolved=0,
               renderedSites=weight(path) if fitting else 0,caps=CAPS)
    return q,truth


def prepare(lang,key,modes,*,slot=1,depth=1,selector="formal",group=1,recursive=False,
            decoy=False,limits=None,long=False,kind="core",profile=False,certified=None):
    limits=limits or {}
    w=Draw(lang,slot)
    if "call" in modes:w.helper_function()
    w.target(recursive,long)
    for i in range(1,depth): w.relay(i)
    for i in range(0,len(modes),group): w.group(modes[i:i+group])
    if decoy:w.deco()
    q=dict(file=w.file,id=lang+"/"+key,lang=lang,source=w.done(),query=getattr(w,selector),
           limits=limits,profile=profile,alternate=w.read if selector=="formal" else w.formal)
    caps=CAPS|limits
    # Frontiers specify which complete lexical routes fit, in source traversal order.
    # All lexical paths remain registered, including those beyond a hard cap.
    cuts=[]
    used=0
    path_cap=0
    for p in w.paths:
        if path_cap==caps["paths"]: cuts=["paths"]; break
        if used+weight(p)>caps["sites"]: cuts=["sites"]; break
        used+=weight(p)
        path_cap+=1
    required=path_cap
    if long:
        cuts=["unit"]; required=0
    elif caps["work"]==0:
        cuts=["work"]; required=0
    elif caps["functions"]==0:
        cuts=["functions"]; required=0
    elif depth>caps["depth"]:
        cuts=["depth"]; required=0
    else:
        # Count each distinct lexical read-owning function once. A bare
        # parameter is optional only in the explicitly marked observation band.
        reads=(selector=="read")+depth-1
        j=int(recursive)
        for mode in modes:
            if mode in {"open","local","branch","loop"}:reads+=1
            if reads>caps["functions"]:
                cuts=["functions"];required=j;break
            j+=2 if mode in {"branch","loop","operand"} else 1
    if certified is not None:
        cuts,required=certified
    prefix=w.paths[:required]
    status=("cut" if cuts else "partial" if w.unresolved or any(not p["complete"] for p in w.paths)
            else "full")
    if kind=="observe":status="observe"
    truth=dict(status=status,family=kind,allPaths=w.paths,prefix=required,
               cuts=[RAILS.get(c,c) for c in cuts],unresolved=w.unresolved,
               renderedSites=sum(map(weight,prefix)),caps=caps)
    return q,truth


def reserve():
    for lang in FILES:
        def case(key,items,**opts):
            return prepare(lang,key,items,**opts)
        def lit(n):
            return ["literal"]*n
        for n in (31,32,47,64,65):
            yield case(f"rows-{n}",lit(n),slot=n%2,selector="read" if n%2==0 else "formal",
                       kind="rows",profile=n in {32,64})
        yield case("pairs",lit(63),slot=0,group=2,kind="reuse")
        yield case("shared",lit(23),slot=0,selector="read",group=23,kind="reuse")
        yield case("framed",["paren"]*39,kind="framed")
        for d,n in ((2,36),(2,37),(3,25),(3,26),(6,13),(6,14),(7,3)):
            yield case(f"layers-{d}-{n}",lit(n),depth=d,slot=(n+d)%2,kind="layers",
                       selector="read" if n%2==0 else "formal",profile=(d,n)==(6,13))
        yield case("contour",["branch"]*4 + lit(29) + ["local"]*6 + ["loop"]*2,kind="mixed")
        yield case("alternating",(["literal","local"]*21)+lit(4),slot=0,kind="mixed",profile=True)
        yield case("abrupt",lit(19)+["loop"]*4+lit(12),kind="mixed",selector="read")
        yield case("auxiliary",lit(38),kind="partial",slot=0,decoy=True)
        yield case("inlet",lit(33)+["open","operand","unknown","call","missing"],kind="partial",selector="read")
        yield case("reentry",lit(41),kind="partial",slot=0,recursive=True,profile=True)
        yield case("early",["open","unknown","operand","call","missing"]+lit(38),kind="partial")
        for n in (31,32,33):
            yield case(f"colors-{n}",lit(3)+["local"]*n,kind="local-cap",selector="read",slot=n%2)
        yield case("formal-only",["local"]*32,kind="observe")
        if lang in {"java","python"}:
            yield case("unit",lit(2),kind="hard",selector="read",long=True)
        else:
            yield case("repeated",lit(9),depth=3,kind="hard",limits={"depth":2})
        for title,items,caps in (
            ("sparse",lit(6),{"functions":1}), ("front",lit(3)+["local"],{"functions":1}),
            ("none",lit(3),{"functions":0}), ("steps",lit(4),{"work":0}),
            ("depth",lit(4),{"depth":0}), ("paths",lit(7),{"paths":4}),
            ("space",lit(8),{"sites":13}), ("definition",["local"]*3,{"sites":7}),
        ):
            yield case("bound-"+title,items,selector="read",slot=0,kind="lowered",limits=caps)
        if lang in {"java","python","typescript"}:
            yield copy_chain(lang,47)
            yield copy_chain(lang,48)
        for index_key,index_cap in (("calls",3),("nodes",24)):
            q,t=case("small-index-"+index_key,lit(11),kind="index",
                     certified=(["caller index limit exceeded"],0))
            q["indexLimits"]={index_key:index_cap}
            t["unresolved"]=None
            yield q,t
        if lang=="cpp":
            # Auxiliary native scope validation has an independent call count limit.
            yield case("native-range",lit(33),group=33,kind="hard",
                       certified=(["native argument inspection limit exceeded"],0))


def ledger():
    pairs=list(reserve())
    q=[p[0] for p in pairs]
    labels={x["id"]:t for x,t in pairs}
    assert len(q)==len(labels)==len({(x["lang"],x["source"],digest(x["query"]),digest([x["limits"],x.get("indexLimits")])) for x in q})
    assert all(t["renderedSites"]<=t["caps"]["sites"] for t in labels.values())
    groups=Counter(t["status"] for t in labels.values())
    info=dict(queries=len(q),languages=len(FILES),profile=sum(x["profile"] for x in q),
              split=dict(groups),inputs=digest(q),truth=digest(labels),
              allPaths=sum(len(t["allPaths"]) for t in labels.values()),
              required=sum(t["prefix"] for t in labels.values() if t["status"]!="observe"))
    return dict(inventory=info,queries=q,labels=labels)


if __name__=="__main__":
    import sys
    out=ledger()
    with Path(sys.argv[1]).open("xb") as f:f.write(pack(out))
    print(json.dumps(out["inventory"],sort_keys=True))
