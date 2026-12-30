"""Independent finite witnesses for inert Java colour selections.

All question bodies are written Java text. The reference functions below
operate only on mathematical booleans and one-letter object classes.
They never parse, import or execute Java.
"""
from __future__ import annotations

from hashlib import sha256
from itertools import product
import json
import re

_CLASSES = {"P":"Shade","A":"Amber","B":"Indigo","C":"Cream","F":"Foam","D":"Dew"}
_INT = {"P":3, "A":12, "B":36, "C":12}
_LONG = {"P":71, "A":17, "C":27}
_STATIC = {"P":90, "A":94, "B":98}
_METHODS = {"i":_INT, "l":_LONG, "s":_STATIC}
_OPEN = "PABCFDXN"
_POS = re.compile(r"«([A-Za-z0-9_]+):|»")


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",",":")).encode()


def _mark(label, value):
    return "«"+label+":"+value+"»"


def _positions(files):
    places, plain = {}, {}
    for file, text in files.items():
        buf, stack, last = bytearray(), [], 0
        for found in _POS.finditer(text):
            buf.extend(text[last:found.start()].encode())
            if found[1]:
                stack.append((found[1],len(buf),buf.count(b"\n")+1))
            else:
                key, start, row = stack.pop()
                if not start < len(buf) or key in places:
                    raise ValueError("duplicate or empty anchor")
                places[key] = dict(file=file, line=row, byteOffset=dict(start=start,end=len(buf)))
            last = found.end()
        buf.extend(text[last:].encode())
        if stack or "«" in buf.decode() or "»" in buf.decode():
            raise ValueError("unbalanced anchor")
        plain[file] = buf.decode()
    return plain, places


def _source(name, body):
    return {"swatches/"+name+".java":"// 颜料 · 色号\npackage swatches;\n"+body+"\n"}


def _declarations(shape):
    text = {}
    for tag, name in _CLASSES.items():
        if shape == "sealed" and tag in {"F","D"}:
            continue
        if shape == "sealed" and tag == "P":
            prototype = _mark("miP","public abstract int tint(int step);")
            text.update(_source(name,"public abstract sealed class Shade permits Amber, Indigo, Cream {\n  "+
                                prototype+"\n}"))
            continue
        members = []
        for key, table in _METHODS.items():
            if tag not in table or (shape=="sealed" and key!="i"):
                continue
            header = {"i":"public int tint(int step)", "l":"public int tint(long step)",
                      "s":"public static int mark(int step)"}[key]
            body = header+" { return "+_mark("r"+key+tag,str(table[tag]))+"; }"
            members.append(_mark("m"+key+tag,body))
        # A tempting overload is invisible when the receiver's declared type is Shade.
        if shape == "ordinary" and tag in {"A","B"}:
            members.append("public int tint(byte step) { return "+("41" if tag=="A" else "43")+"; }")
        declaration = "public class Shade" if tag=="P" else "public final class "+name+" extends Shade"
        text.update(_source(name, declaration+" {\n  "+"\n  ".join(members)+"\n}"))
    return text


def site(receiver, expected, *, signature="i", owner="P", arg="4"):
    """Expected identifies concrete method owners, not allocation classes."""
    return (receiver,expected,signature,owner,arg)


def _method_owner(signature, source, receiver):
    if receiver == "-":
        return "-"
    if signature == "s":
        return source
    if receiver == "N":
        return "-"
    if receiver in {"X","?"}:
        return receiver
    if receiver not in _CLASSES:
        raise ValueError("unknown receiver tag")
    return receiver if receiver in _METHODS[signature] else "P"


def _cross_check(sites, model, domain, label):
    records = []
    for a,b,s in product((False,True),(False,True),domain):
        receivers = model(a,b,s)
        if len(receivers) != len(sites):
            raise ValueError("reference arity in "+label)
        targets = "".join(_method_owner(site[2],site[3],recv)
                          for site,recv in zip(sites,receivers,strict=True))
        records.append(dict(a=a,b=b,s=s,receivers=receivers,targets=targets))
    for i,(_,expected,_,_,_) in enumerate(sites):
        observed = {r["targets"][i] for r in records}-{"-"}
        if "X" in observed:
            observed = {"X"}
        if "?" in observed:
            observed = {"?"}
        if not observed or observed!=set(expected):
            raise ValueError((label,i,expected,observed))
    return records


def cases():
    rows = []

    def add(family, name, body, sites, model, *, params="", domain="_", shape="ordinary", members=""):
        traces = _cross_check(sites,model,domain,name)
        code = body
        for index,(recv,expected,signature,owner,arg) in enumerate(sites,1):
            flag = "#"+str(index)
            if code.count(flag)!=1:
                raise ValueError("call count")
            expression = _mark("q"+str(index), _mark("u"+str(index),recv)+
                               (".mark(" if signature=="s" else ".tint(")+arg+")")
            code = code.replace(flag,expression)
        if "#" in code:
            raise ValueError("unregistered call")
        formals = "boolean a, boolean b"+(", "+params if params else "")
        board = ("public final class Strip {\n"+members+"  public int sample("+formals+") {\n    "+
                 code.replace("\n","\n    ")+"\n  }\n}")
        src, loc = _positions(_declarations(shape) | _source("Strip",board))
        queries = []
        for i,(_,expected,sig,owner,_) in enumerate(sites,1):
            kind = {"X":"open","?":"incomplete"}.get(expected,"finite")
            actual = [] if kind!="finite" else [
                dict(method=loc["m"+sig+tag],result=loc["r"+sig+tag],value=_METHODS[sig][tag])
                for tag in expected]
            q = dict(id=f"J{len(rows)+1:03}.{i}", policy=kind, selection=loc[f"q{i}"], receiver=loc[f"u{i}"],
                     targets=actual, declaration=loc.get("m"+sig+owner),
                     values=sorted({entry["value"] for entry in actual}))
            if kind!="incomplete" and not q["declaration"]:
                raise ValueError("missing compile-time declaration")
            queries.append(q)
        rows.append(dict(family=family,name=name,files=src,queries=queries,witnesses=traces))

    # Finite reference semantics use a,b for booleans and s for an optional input receiver.
    # P is Shade. A,B,C are the three overriding pigments. F,D inherit Shade's body.
    # N is null. X denotes an arbitrary fresh override and ? an omitted declaration.
    # A dash marks a point not reached along the given path.
    # Draw from two independently assigned palettes and choose what is kept.
    pick = "Shade coat = a ? new Amber() : new Indigo();\n"
    alt = "Shade edge = b ? new Cream() : new Indigo();\n"
    pair = pick + alt
    add("choice", "paired-cross",
        pair+"Shade wash = a ? edge : coat;\nreturn #1;",
        [site("wash","BC")], lambda a,b,s:"C" if a and b else "B")
    add("choice", "paired-copy",
        pair+"Shade wash = b ? coat : edge;\nreturn #1;",
        [site("wash","AB")], lambda a,b,s:"A" if a and b else "B")
    add("choice", "mix-or-keep",
        pair+"if (a != b) { coat = edge; }\nreturn #1;",
        [site("coat","ABC")], lambda a,b,s:("A" if a else "C") if b else "B")
    add("choice", "paired-same",
        pair+"if (!a) { coat = new Cream(); }\nint light = #1;\nreturn #2;",
        [site("coat","AC"), site("edge","BC")], lambda a,b,s:("A" if a else "C")+("C" if b else "B"))
    add("choice", "mix-and-refine",
        pair+"if (!b) { edge = coat; } else if (a) { edge = new Amber(); }\nreturn #1;",
        [site("edge","ABC")], lambda a,b,s:"A" if a else ("C" if b else "B"))
    add("choice", "two-references-one-body",
        "Shade coat = a ? new Foam() : new Dew();\nif (b) coat = new Shade();\nreturn #1;",
        [site("coat","P")], lambda a,b,s:"P" if b else ("F" if a else "D"))
    add("choice", "inherited-or-overridden",
        "Shade coat = a ? new Foam() : new Amber();\nif (b) coat = new Dew();\nreturn #1;",
        [site("coat","AP")], lambda a,b,s:"D" if b else ("F" if a else "A"))
    add("choice", "nested-overwrite",
        "Shade coat = new Indigo();\nif (a) { coat = new Foam(); if (b) coat = new Cream(); } "+
        "else if (b) { coat = new Amber(); }\nreturn #1;",
        [site("coat","ABCP")], lambda a,b,s:("C" if b else "F") if a else ("A" if b else "B"))
    add("choice", "final-at-join",
        "final Shade coat;\nif (a && !b) coat = new Amber(); else coat = new Cream();\nreturn #1;",
        [site("coat","AC")], lambda a,b,s:"A" if a and not b else "C")
    add("choice", "blank-reassigned",
        "Shade coat;\nif (a) { coat = new Cream(); coat = new Amber(); } "+
        "else { coat = new Foam(); coat = new Indigo(); }\nif (b) coat = new Amber();\nreturn #1;",
        [site("coat","AB")], lambda a,b,s:"A" if a or b else "B")
    add("choice", "double-site-after-replacement",
        "Shade coat = new Foam();\nif (a != b) coat = new Amber();\nint warm = #1;\n"+
        "if (a == b) coat = new Indigo();\nreturn #2;",
        [site("coat","AP"),site("coat","AB")],lambda a,b,s:"AA" if a!=b else "FB")

    # Each assignment changes a local reference only. No object can be mutated by these methods.
    add("alias", "old-and-new", pair+"Shade kept = coat;\ncoat = edge;\nedge = new Foam();\n"+
        "int first = #1;\nint next = #2;\nreturn #3;",
        [site("kept","AB"),site("coat","BC"),site("edge","P")],
        lambda a,b,s:("A" if a else "B")+("C" if b else "B")+"F")
    add("alias", "swap-copies",
        pair+"Shade tmp = edge;\nif (a) { edge = coat; coat = tmp; }\nint first = #1;\nreturn #2;",
        [site("coat","BC"),site("edge","ABC")],
        lambda a,b,s:("C" if a and b else "B")+("A" if a else ("C" if b else "B")))
    add("alias", "transitive",
        pick+"Shade first = coat;\nShade echo = first;\nif (b) first = new Cream();\ncoat = first;\n"+
        "int old = #1;\nreturn #2;",
        [site("echo","AB"),site("coat","ABC")],
        lambda a,b,s:("A" if a else "B")+("C" if b else ("A" if a else "B")))
    add("alias", "reverse-copy",
        pick+"Shade echo = coat;\nif (b) { coat = new Cream(); echo = coat; } "+
        "else { coat = new Foam(); }\nreturn #1;",
        [site("echo","ABC")],lambda a,b,s:"C" if b else ("A" if a else "B"))
    add("alias", "inside-both-arms",
        "Shade keep;\nShade coat = new Dew();\n"+
        "if (a) { coat = new Amber(); keep = coat; coat = new Indigo(); } "+
        "else { coat = new Cream(); keep = coat; coat = new Foam(); }\nint first = #1;\nreturn #2;",
        [site("keep","AC"),site("coat","BP")],lambda a,b,s:"AB" if a else "CF")
    add("alias", "only-one-changed",pair+
        "Shade keep = coat;\nif (b) coat = edge;\nif (a) keep = coat;\nreturn #1;",
        [site("keep","ABC")],lambda a,b,s:("C" if b else "A") if a else "B")
    add("alias", "fresh-copy-by-reference",pick+
        "Shade other = coat;\nif (b) other = new Amber();\nif (other == coat) return #1;\nreturn #2;",
        [site("other","AB"),site("other","A")],
        lambda a,b,s:"-A" if b else (("A" if a else "B")+"-"))
    add("alias", "equality-partition",
        "Shade left = new Amber(); Shade right = new Indigo();\n"+
        "Shade coat = a ? left : right;\nShade edge = b ? left : right;\n"+
        "if (coat != edge) return #1;\nreturn #2;",
        [site("coat","AB"),site("edge","AB")],
        lambda a,b,s:(("A" if a else "B")+"-") if a!=b else ("-"+("A" if b else "B")))
    add("alias", "identity-refines",
        "Shade older = new Indigo();\nShade coat = a ? older : new Amber();\n"+
        "if (b) coat = new Indigo();\nif (coat == older) return #1;\nreturn #2;",
        [site("coat","B"),site("coat","AB")],lambda a,b,s:"B-" if a and not b else ("-B" if b else "-A"))
    add("alias", "chained-assignments", pair+
        "Shade backup = coat;\nif (b) { edge = coat = new Cream(); } else { edge = backup; }\n"+
        "int first = #1;\nreturn #2;",
        [site("edge","ABC"),site("backup","AB")],
        lambda a,b,s:("C" if b else ("A" if a else "B"))+("A" if a else "B"))

    # A location need not be reached for every possible input. Keep normal outcomes only.
    add("feasibility", "selective-return",
        pair+"if (!a && !b) return 0;\nif (a) edge = coat;\nreturn #1;",
        [site("edge","AC")],lambda a,b,s:"A" if a else ("C" if b else "-"))
    add("feasibility", "dead-combination", pick+
        "if (b && a) coat = new Foam();\nif (a && b) return 0;\nreturn #1;",
        [site("coat","AB")], lambda a,b,s:"-" if a and b else ("A" if a else "B"))
    add("feasibility", "only-one-outcome", pick+
        "if (!a) coat = new Cream();\nif (a || b) return 0;\nreturn #1;",
        [site("coat","C")], lambda a,b,s:"-" if a or b else "C")
    add("feasibility", "copied-test", pick+
        "boolean keep = a;\na = b;\nif (keep) coat = new Indigo();\nreturn #1;",
        [site("coat","B")],lambda a,b,s:"B")
    add("feasibility", "rebound-test", pick+
        "boolean keep = a;\na = b;\nif (a != keep) coat = new Cream();\nreturn #1;",
        [site("coat","ABC")],lambda a,b,s:"C" if a!=b else ("A" if a else "B"))
    add("feasibility", "return-arm-and-tail", pair+
        "if (a && b) return #1;\nif (!a) coat = edge;\nreturn #2;",
        [site("edge","C"),site("coat","ABC")],
        lambda a,b,s:"C-" if a and b else ("-A" if a else ("-C" if b else "-B")))
    add("feasibility", "right-short-circuit", pick+
        "if (a && #1 > 8) return 0;\nif (b || #2 > 8) return 1;\nreturn 2;",
        [site("coat","A"),site("coat","B")],lambda a,b,s:"A-" if a else ("--" if b else "-B"))
    add("feasibility", "guarded-expression", pair+
        "return b ? #1 : #2;",
        [site("coat","AB"),site("edge","B")],
        lambda a,b,s:(("A" if a else "B")+"-") if b else "-B")
    add("feasibility", "exceptional-branch", pick+
        "if (b && a) coat = null;\nif (!a && !b) coat = null;\nreturn #1;",
        [site("coat","AB")],lambda a,b,s:"N" if a==b else ("A" if a else "B"))
    add("feasibility", "only-null-or-same", pair+
        "if (!a) coat = null;\nif (a && b) coat = edge;\nreturn #1;",
        [site("coat","AC")],lambda a,b,s:("C" if b else "A") if a else "N")
    add("feasibility", "abrupt-before-query",pick+
        "Shade test = a ? null : new Cream();\nint factor = test.tint(2);\nreturn #1;",
        [site("coat","B")],lambda a,b,s:"-" if a else "B")
    # Lookup uses the receiver's declared type before dynamic dispatch.
    add("signature", "same-sites-different-signatures", pick+"int tiny = #1;\nreturn #2;",
        [site("coat","AB",arg="(byte)2"),site("coat","AP",signature="l",arg="2L")],
        lambda a,b,s:"AA" if a else "BB")
    add("signature", "overrides-coincide",
        "Shade coat = a ? new Amber() : new Cream();\nif (b) coat = new Cream();\nint large = #1;\nreturn #2;",
        [site("coat","AC",signature="l",arg="1L << 2"),site("coat","AC",arg="(short)2")],
        lambda a,b,s:"AA" if a and not b else "CC")
    add("signature", "both-inherit-wide",
        "Shade coat = a ? new Indigo() : new Dew();\nif (b) coat = new Foam();\nreturn #1;",
        [site("coat","P",signature="l",arg="1L")],
        lambda a,b,s:"F" if b else ("B" if a else "D"))
    add("signature", "static-then-instance",
        pair+"if (a) coat = edge;\nint first = #1;\nreturn #2;",
        [site("coat","P",signature="s"),site("coat","BC")],
        lambda a,b,s:"CC" if a and b else "BB")
    add("signature", "null-static-vs-virtual",
        pick+"if (!a || b) coat = null;\nint first = #1;\nreturn #2;",
        [site("coat","P",signature="s"),site("coat","A")],
        lambda a,b,s:"AA" if a and not b else "NN")
    add("signature", "static-ignores-dynamic",
        "Shade coat = source;\nif (a) coat = new Amber();\nif (b) coat = new Indigo();\nreturn #1;",
        [site("coat","P",signature="s")],lambda a,b,s:"B" if b else ("A" if a else s),
        domain=_OPEN,params="Shade source")
    add("signature", "boolean-typed-argument",
        "Shade coat = new Dew();\nif (a) coat = new Cream();\nif (b) coat = new Amber();\nreturn #1;",
        [site("coat","ACP",signature="l",arg="a ? 2L : 3")],
        lambda a,b,s:"A" if b else ("C" if a else "D"))
    add("signature", "value-type-does-not-narrow",
        pair+"if (a == b) edge = coat;\nreturn #1;",
        [site("edge","ABC",arg="b ? (byte)1 : 3")],
        lambda a,b,s:("A" if a else "C") if b else "B")

    # A method argument need not be a closed set of dynamic receivers.
    add("arguments", "unseen-after-join",
        pick+"if (b && a) coat = source;\nreturn #1;",
        [site("coat","X")],lambda a,b,s:s if a and b else ("A" if a else "B"),
        domain=_OPEN,params="Shade source")
    add("arguments", "dead-unseen-after-join",
        pick+"if (b && a) coat = source;\nif (a && b) return 0;\nreturn #1;",
        [site("coat","AB")],lambda a,b,s:"-" if a and b else ("A" if a else "B"),
        domain=_OPEN,params="Shade source")
    add("arguments", "old-argument-shadow",
        "Shade old = paint;\nif (a) paint = new Amber(); else paint = new Indigo();\n"+
        "int known = #1;\nif (!b) old = paint;\nreturn #2;",
        [site("paint","AB"),site("old","X")],
        lambda a,b,s:("A" if a else "B")+(s if b else ("A" if a else "B")),
        domain=_OPEN,params="Shade paint")
    add("arguments", "alias-copy-at-join",
        "Shade saved = paint;\nif (a) { paint = new Cream(); saved = paint; } "+
        "else { saved = new Amber(); }\nif (b) paint = saved;\nint left = #1;\nreturn #2;",
        [site("saved","AC"),site("paint","X")],
        lambda a,b,s:"CC" if a else ("AA" if b else "A"+s), domain=_OPEN,params="Shade paint")
    add("arguments", "filtered-external",
        "Shade coat = a ? paint : new Amber();\nif (a && b) coat = new Foam();\n"+
        "if (a && !b) return 0;\nreturn #1;",
        [site("coat","AP")],lambda a,b,s:("F" if b else "-") if a else "A",
        domain=_OPEN,params="Shade paint")
    add("arguments", "final-class-parameter",
        "Shade coat = source;\nif (a) coat = new Indigo();\nif (b) coat = new Foam();\nreturn #1;",
        [site("coat","ABP")],lambda a,b,s:"F" if b else ("B" if a else s),
        domain="AN",params="Amber source")
    add("arguments", "explicit-copy-before-write",
        "Shade backup = source;\nif (b) source = new Indigo();\nsource = new Foam();\n"+
        "if (a) backup = source;\nint n = #1;\nreturn #2;",
        [site("source","P"),site("backup","X")],lambda a,b,s:"F"+("F" if a else s),
        domain=_OPEN,params="Shade source")
    add("arguments", "null-filter",
        pick+"if (a && source != null) coat = source;\nif (b) coat = new Cream();\nreturn #1;",
        [site("coat","X")],lambda a,b,s:"C" if b else (("A" if s=="N" else s) if a else "B"),
        domain=_OPEN,params="Shade source")
    add("arguments", "skip-external-branch",
        "Shade work = new Cream();\nif (a) work = source;\nif (!a) return #1;\n"+
        "if (b) work = new Cream();\nreturn #2;",
        [site("work","C"),site("work","X")],lambda a,b,s:("-"+("C" if b else s)) if a else "C-",
        domain=_OPEN,params="Shade source")
    add("arguments", "typed-reference-erased",
        "Shade coat = a ? new Amber() : new Indigo();\n"+
        "if (b) coat = new Foam();\nreturn #1;",
        [site("coat","ABP")],lambda a,b,s:"F" if b else ("A" if a else "B"))
    add("arguments", "opaque-chain",
        "Shade first = source;\nShade last = a ? first : new Amber();\n"+
        "first = new Cream();\nif (b) last = first;\nreturn #1;",
        [site("last","X")],lambda a,b,s:"C" if b else (s if a else "A"),
        domain=_OPEN,params="Shade source")

    # Every permitted subclass is final and the base itself is abstract.
    add("closed", "permitted-only",
        "Shade coat = paint;\nif (a && b) coat = new Cream();\nreturn #1;",
        [site("coat","ABC")],lambda a,b,s:"C" if a and b else s,
        domain="ABCN",params="Shade paint",shape="sealed")
    add("closed", "excluding-distinct-value",
        "Shade coat = paint;\nif (coat instanceof Indigo) coat = new Cream();\n"+
        "if (a && b) coat = new Amber();\nreturn #1;",
        [site("coat","AC")],lambda a,b,s:"A" if a and b else ("C" if s=="B" else s),
        domain="ABCN",params="Shade paint",shape="sealed")
    add("closed", "exact-class-test",
        "Shade coat = a ? paint : new Indigo();\nif (coat instanceof Amber) return #1;\nreturn #2;",
        [site("coat","A"),site("coat","BC")],
        lambda a,b,s:("A-" if s=="A" else "-"+s) if a else "-B",
        domain="ABCN",params="Shade paint",shape="sealed")
    add("closed", "no-input-open",
        pair+"if (b && !a) coat = edge;\nreturn #1;",
        [site("coat","ABC")],lambda a,b,s:"A" if a else ("C" if b else "B"),shape="sealed")
    add("closed", "only-normal-completions",
        "Shade coat = a ? paint : null;\nif (b) coat = new Indigo();\n"+
        "if (coat instanceof Cream) return 0;\nreturn #1;",
        [site("coat","AB")],lambda a,b,s:"B" if b else (("-" if s=="C" else s) if a else "N"),
        domain="ABCN",params="Shade paint",shape="sealed")

    # The omitted class could always be completed by a distinct override.
    add("partial", "unknown-subclass",
        pick+"if (a && b) coat = new Unlisted();\nreturn #1;",
        [site("coat","?")],lambda a,b,s:"?" if a and b else ("A" if a else "B"))
    add("partial", "missing-field-type",
        "Shade coat = a ? alt : new Indigo();\nif (b) coat = new Foam();\nreturn #1;",
        [site("coat","?")],lambda a,b,s:"F" if b else ("?" if a else "B"),
        members="  private final Unlisted alt = new Unlisted();\n")
    add("partial", "incomplete-parameter",
        "Shade coat = new Amber();\nif (!a) coat = paint;\nif (b) coat = new Cream();\nreturn #1;",
        [site("coat","?")],lambda a,b,s:"C" if b else ("A" if a else "?"),
        params="Unlisted paint")
    if len({encode(row["files"]) for row in rows})!=len(rows):
        raise ValueError("duplicate snapshot")
    if len({(r["family"],r["name"]) for r in rows})!=len(rows):
        raise ValueError("duplicate registration")
    return rows


if __name__=="__main__":
    rows = cases()
    print(sha256(encode(rows)).hexdigest(),len(rows),sum(len(r["queries"]) for r in rows))

