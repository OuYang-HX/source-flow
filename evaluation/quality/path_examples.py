"""Classroom contracts for already implemented position and declaration facts.

Only syntax and byte positions enter ast-grep. An application supplies the
component boundaries, the identity of its option parameters, the need for
written documentation and the set of permitted copy operations.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path

from . import classroom_positions, component_roles, contextual_evidence
from .replay import _check, _json
from .structural import _sha

NAMES = {1057: "designated-data-operations-only-via-declared-manager",
         1059: "required-nonempty-local-technical-documentation",
         1066: "serializable-class-requires-written-field-output-hook",
         1098: "selected-pointer-requires-explicit-copy-control",
         1105: "designated-machine-adapters-only-in-isolation-modules",
         1112: "designated-execution-option-needs-local-parameter-tag"}

_FUNCTIONS = {
    "java": "method_declaration", "py": "function_definition",
    "js": "function_declaration", "ts": "function_declaration",
    "tsx": "function_declaration", "ets": "function_declaration",
    "go": "function_declaration", "rs": "function_item",
    "c": "function_definition", "cpp": "function_definition",
}
SELECTORS = {"member-"+ext: kind for ext,kind in _FUNCTIONS.items()}
SELECTORS.update({"serial-java":"class_declaration", "copy-cpp":"struct_specifier",
                  "invoke-java":"method_invocation", "invoke-py":"call"})


def _span(prefix, text):
    start = len(prefix.encode())
    return dict(start=start,end=start+len(text.encode()))


def _selected(file, before, token, after, fact, anchor, **extra):
    site = _span(before,token)
    return dict(file=file, source=before+token+after, site=site,
                fact=fact, anchor=anchor+"-"+file.split(".")[-1], **extra)


def _docs():
    for ext in _FUNCTIONS:
        first = "class Tile {\n" if ext=="java" else "package frame\n" if ext=="go" else ""
        last = "\n}\n" if ext=="java" else "\n"
        for option in (False,True):
            if option and ext in {"go","rs","py"}:
                continue
            # For the execution option exercise, an external declaration maps
            # a specific entry parameter to the named run mode. No matching
            # by spelling of an option, function or parameter is performed.
            for arg1,arg2 in (("size","repeat"),("rows","passes")):
                name = "Layout"
                if ext=="java":
                    fn = f"static int {name}(int {arg1}, int {arg2}) {{ return {arg1}; }}"
                elif ext=="go":
                    fn = f"func {name}({arg1}, {arg2} int) int {{ return {arg1} }}"
                elif ext=="rs":
                    fn = f"fn {name}({arg1}: i32, {arg2}: i32) -> i32 {{ {arg1} }}"
                elif ext=="py":
                    fn = f"def {name}({arg1}, {arg2}):\n    return {arg1}"
                elif ext in {"c","cpp"}:
                    fn = f"int {name}(int {arg1}, int {arg2}) {{ return {arg1}; }}"
                else:
                    t = "" if ext=="js" else ": number"
                    fn = f"function {name}({arg1}{t}, {arg2}{t}){t} {{ return {arg1}; }}"
                if option:
                    for idx,arg in enumerate((arg1,arg2)):
                        for tags in ((arg1,arg2), (arg2,arg1), (arg1,), (arg2,), ("old",)):
                            doc = "/** Render mode\n"+"".join(" * @param "+s+" count\n" for s in tags)+" */\n"
                            prefix = first+doc
                            point = _span(prefix+fn[:fn.index(arg)],arg)
                            q = _selected("Tile."+ext,prefix,fn,last,"doc_bindings","member",option=point)
                            yield q,dict(cwe=1112,changed=arg not in tags,index=idx,tagCount=len(tags))
                else:
                    for present in (True,False):
                        doc,body = "",fn
                        if present:
                            if ext=="py":
                                body = body.replace("    return", '    """Lay out tiles."""\n    return')
                            elif ext in {"go","rs"}:
                                doc = ("//" if ext=="go" else "///")+" Layout counts tiles.\n"
                            else:
                                doc = "/** Layout counts tiles. */\n"
                        q = _selected("Tile."+ext,first+doc,body,last,"doc_bindings","member")
                        yield q,dict(cwe=1059,changed=not present)


def _serial():
    for field in ("tone","size","index"):
        header = "final class Palette implements java.io.Serializable {\n    private int "+field+";\n"
        suffix = "(java.io.ObjectOutputStream stream) throws java.io.IOException {}"
        for decl,present in (("",False),("private void writeObject"+suffix,True),
                             ("private void writeObject(int stream) {}",False),
                             ("private void writeTo"+suffix,False)):
            token = header+("    "+decl+"\n" if decl else "")+"}"
            q = _selected("Palette.java","// 色板\n",token,"\n","serialization_methods","serial")
            yield q,dict(cwe=1066,changed=not present)


def _copy():
    choices = [dict(form="deleted",status="deleted"),dict(form="handwritten",status="handwritten")]
    for field in ("ink","point","tone"):
        first = "// 图形\n"
        head = "struct Mark {\n  int *"
        for ctor in (False,True):
            for assign in (False,True):
                token = head+field+" = nullptr;\n"
                if ctor:
                    token += "  Mark(const Mark&) = delete;\n"
                if assign:
                    token += "  Mark& operator=(const Mark&) = delete;\n"
                policy = dict(members=[dict(**_span(first+head,field),constructor=choices,assignment=choices)])
                q = _selected("Mark.cpp",first,token+"}",";\n","copy_policy","copy",contract=policy)
                yield q,dict(cwe=1098,changed=not (ctor and assign),ctor=ctor,assign=assign)


def freeze():
    questions, labels = [], []
    for q,y in (*_docs(),*_serial(),*_copy()):
        uid = _sha(_json(q))
        questions.append(dict(q,id=uid))
        labels.append(dict(y,id=uid))
    _check(len({q["id"] for q in questions})==len(questions),"duplicate classroom selection")
    return questions,labels


def population(questions):
    cases, per_role = {}, {}
    for q in questions:
        name = "case"+q["id"][:16]+Path(q["file"]).suffix
        cases[name] = q["id"],q["source"],[[q["anchor"],q["site"]["start"],q["site"]["end"]]]
    _check(len(cases)==len(questions),"duplicate input filename")
    # The architecture trial already has independent manual byte positions.
    # Every expected call in the manager trial and every listed adapter are
    # queried, even when the design check cannot establish a total answer.
    for r in component_roles.inventory()["rows"]:
        uid = r["stream"]+"-"+str(r["step"])
        by_file = defaultdict(set)
        if r["group"]=="manager":
            refs = [s[0] for s in r["sites"]]
            kind = "invoke"
        else:
            refs = r["contract"]["adapters"]
            kind = "member"
        for f,a,b in refs:
            if f in r["sources"]:
                by_file[f].add((kind+"-"+f.split(".")[-1],a,b))
        per_role[uid] = []
        for n,(file,spans) in enumerate(sorted(by_file.items())):
            key = uid+"-"+str(n)
            per_role[uid].append(key)
            cases[key+Path(file).suffix] = key, r["sources"][file],sorted(spans)
    return cases,per_role


def manifest():
    questions,labels = freeze()
    cases,per_role = population(questions)
    return dict(queries=_sha(_json(questions)),labels=_sha(_json(labels)),count=len(questions),
                roleManifest=component_roles.FROZEN,roleInputs=_sha(_json(per_role)),
                **classroom_positions.inventory(cases,SELECTORS))


def observe(questions,reverse=False):
    from jstring import Inspector
    replies = {}
    for q in reversed(questions) if reverse else questions:
        file, key = q["file"],q["fact"]
        view = Inspector({file:q["source"]})
        def query():
            if "contract" in q:
                return view.assess(file,**q["site"],fact=key,contract=q["contract"])
            return view.at(file,**q["site"],facts=key)
        reply = query()
        _check(query()==reply,"unstable selected facts")
        replies[q["id"]] = reply
    return replies


def grade(q,y,reply):
    _check(reply["file"]==q["file"] and reply["byteOffset"]==q["site"] and
           list(reply["facts"])==[q["fact"]],"wrong selected declaration")
    r = reply["facts"][q["fact"]]
    if not r["complete"]:
        _check(r["reasons"],"missing refusal reason")
        return None
    _check(not r["reasons"] and r["assumptions"],"inconsistent conditional fact")
    if y["cwe"]==1059:
        _check(r["status"] in {"absent","attached"} and
               bool(r["documentation"])==(r["status"]=="attached"),"missing documentation span")
        return r["status"]=="absent" or r["empty"] is not False
    if y["cwe"]==1112:
        p = r["parameters"]
        if p["status"]!="checked":
            return None
        _check(len(p["formals"])==2 and p["formals"][y["index"]]["byteOffset"]==q["option"] and
               len(p["tags"])==y["tagCount"],"wrong option binding")
        return all(tag["index"]!=y["index"] for tag in p["tags"])
    if y["cwe"]==1066:
        _check(r["marker"] is not None,"missing serialization marker")
        hook, = (a for a in r["rows"] if a["role"]=="write-fields")
        _check(bool(hook["matched"])==(hook["status"]=="declared"),"invalid declaration status")
        return hook["matched"] is None
    _check(y["cwe"]==1098,"unrecognized declaration")
    check, = r["checks"]
    _check(check["member"]["byteOffset"]=={k:q["contract"]["members"][0][k] for k in ("start","end")}
           and check["copyConstructor"] is y["ctor"] and check["copyAssignment"] is y["assign"],
           "copy declaration mismatch")
    return r["verdict"]=="deviates"


def tally(replies,hits,roles):
    questions,labels = freeze()
    population_,per_role = population(questions)
    transport,reached = classroom_positions.account(population_, SELECTORS, hits)
    _check(replies.keys()=={q["id"] for q in questions},"missing selected response")
    counts,grades = defaultdict(Counter), Counter()
    for q,y in zip(questions,labels,strict=True):
        actual = grade(q,y,replies[q["id"]])
        if q["id"] not in reached:
            actual = None
        grades["unknown" if actual is None else "conditional" if actual==y["changed"] else "wrong"] += 1
        contextual_evidence._record(counts,y["cwe"],q["file"],y["changed"],actual,conditional=True)
    roles_seen = set()
    for r in component_roles.inventory()["rows"]:
        uid = r["stream"]+"-"+str(r["step"])
        roles_seen.add(uid)
        reply = roles[uid]
        _check(not component_roles._grade(r,reply,reply),"mismatched component evidence")
        if r["status"]=="unknown":
            grades["role-guard"] += 1
            continue
        file = next(iter(r["sources"]))
        if r["group"]=="manager":
            code, expected = 1057, r["status"]=="deviation"
            observed = any(s["role"]=="outside" for s in reply["sites"])
        else:
            code = 1105
            expected = any(x in r["contract"]["adapters"] for x in r["misplaced"])
            observed = any(x["outside"] and x["role"]=="adapter" for x in reply["definitions"])
        if not per_role[uid] or not set(per_role[uid])<=reached:
            observed = None
        grades["role-unknown" if observed is None else "role-conditional" if observed==expected else "wrong"] += 1
        contextual_evidence._record(counts,code,file,expected,observed,conditional=True)
    _check(roles_seen==roles.keys(),"changed architecture population")
    stats, additions = {},[]
    for (code,language),items in sorted(counts.items()):
        stats.setdefault(str(code),{})[language] = items
        if items["correctPositive"] and items["correctNegative"] and not items["wrong"]:
            additions.append(dict(cwe=code,language=language,contract=NAMES[code],
                                  **{k:items[k] for k in ("positive","negative","positiveMissed",
                                                        "negativeRetained","unknown")}))
    return additions,dict(transport=transport,grades=grades,stats=stats)
