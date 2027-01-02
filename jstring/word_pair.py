"""Compare the outputs of matching caller paths on identical open inputs."""
from copy import copy
from itertools import product
from math import prod
import re

from .choice_words import _guard_row,_order,assemble
from .decision_errors import Unsupported
from .invocation_vectors import vectors
from .range_program import need
from .review_inputs import _member
from .word_bridge import classes,verify
from .word_effects import _ROWS,_limit
from .word_flags import classify
from .word_identity import _Text
from .word_lookups import check as check_lookups


class Route:
    def __init__(self,model,code,roots,steps,flags):
        self.model = copy(model)
        self.code,self.roots = code,roots
        self.sites = [s["call"] for s in steps]
        self.keys = [k for k in code if k in model.inputs.positions]
        self.order = _order(model,code)
        self.roles,self.inputs = {},{}
        for k in self.keys:
            node = model.nodes[k]
            need(_member(steps[0]["owner"],node["site"]),"input outside aligned route")
            i = node["index"]
            need(i not in self.roles,"more than one binding for an input position")
            self.roles[i] = k in flags
            self.inputs[k] = i

    def observe(self,side,assignment):
        model = self.model
        words = dict(model.literal_words)
        variant = []
        for key in self.keys:
            pos = self.inputs[key]
            value = assignment[pos]
            if self.roles[pos]:
                variant.append((value,1))
            else:
                effects,examples = value
                variant.append((effects[side],len(examples)))
                words[key] = examples[0] if len(examples)==1 else (-1-pos,)
        row = _guard_row(model,self.code,self.keys,variant,self.order)
        check_lookups(model,row)
        if model.gate[row]!="1":
            return None
        return tuple(assemble(model,self.code,[k],row,words) for k in self.roots)


def routes(model,roots,names):
    stages = model.routes.stages
    need(type(names) is list and len(names)==len(stages)
         and all(type(n) is str and re.fullmatch("[a-f0-9]{64}",n) for n in names))
    identities,links = {},{}
    for stage,name in zip(stages,names,strict=True):
        scope = stage["owner"]
        key = scope["file"],scope["byteOffset"]["start"]
        need(identities.setdefault(key,name)==name)
        for edge in stage.get("controlParents",[]):
            links[edge["invocation"]] = (None,name)
    for node in model.nodes:
        if node["kind"]=="incoming-parameter":
            for edge in node["edges"]:
                link = edge["caller"],edge["callee"]
                need(links.setdefault(edge["invocation"],link)==link)
    result = {}
    for code,_ in vectors(model,roots,"paired text paths"):
        flags = classify(model,code,roots) if model.flags else set()
        indices = [i for i,s in enumerate(stages) if s["invocation"] in model.selected]
        key = tuple(names[i] for i in indices)
        steps = [stages[i] for i in indices]
        need(len(set(key))==len(key) and key not in result,"ambiguous named text path")
        for i,step in enumerate(steps[:-1]):
            a,b = links[step["invocation"]]
            need((a is None or a==key[i]) and b==key[i+1],"disconnected caller path")
        result[key] = Route(model,code,roots,steps,flags)
    model.routes.complete()
    return result


def _unary(words,letter):
    # Over a single-letter domain all varying words commute with that
    # letter and each other. Preserve separators from outside the domain.
    def normalize(word):
        pending,result = [],[]
        for token in word:
            if token<0 or token==letter:
                pending.append(token)
            else:
                result.extend(sorted(pending))
                pending.clear()
                result.append(token)
        result.extend(sorted(pending))
        return result
    return [normalize(word) for word in words]


def _witness(left,right,values,spend):
    """A differing symbolic word alone is insufficient. Exhibit a concrete
    difference inside the exact class before reporting a value change.
    """
    positions = sorted({-c-1 for word in (left,right) for c in word if c<0})
    choices = [values[pos][1] for pos in positions]
    _limit(prod(map(len,choices))<=128)
    for variant in product(*choices):
        selected = dict(zip(positions,variant,strict=True))
        def expand(word):
            cost = sum(1 if c>=0 else len(selected[-1-c]) for c in word)
            spend(cost+len(word))
            return tuple(x for c in word for x in ((c,) if c>=0 else selected[-1-c]))
        if expand(left)!=expand(right):
            return True
    return False


def compare(left,right,bridge,spend):
    need(type(bridge) is dict and bridge.keys()=={"symbols","owners"})
    names = bridge["owners"]
    need(type(names) is list and len(names)==2)
    models = []
    for f in (left,right):
        entry = dict(inputs="open")
        if f.get("flags")=="booleans":
            entry["flags"] = "booleans"
        model = _Text(f["nodes"],f["proof"],f["guards"],entry)
        model.extra_actions = f["proof"]["joint"]["extra"]
        models.append(model)
    symbols = verify(bridge["symbols"],models)
    before,after = (routes(m,f["roots"],owner) for m,f,owner in zip(models,(left,right),names,strict=True))
    counts = dict(addedPaths=0,removedPaths=0,same=0,changed=0,arrived=0,departed=0,excluded=0)
    first,partition = None,None
    rows = 0

    def note(kind,a,b):
        nonlocal first
        counts[kind] += 1
        if first is None and kind not in ("same","excluded"):
            first = dict(change=kind,before=a.sites if a else None,after=b.sites if b else None)

    for key in sorted(before.keys()|after.keys()):
        a,b = before.get(key),after.get(key)
        if not a or not b:
            note("addedPaths" if b else "removedPaths",a,b)
            continue
        roles = dict(a.roles)
        for pos,role in b.roles.items():
            need(roles.setdefault(pos,role)==role,"changed text input type")
        if partition is None and False in roles.values():
            partition = classes(models,symbols,spend)
        positions = sorted(roles)
        cols = [(False,True) if roles[i] else partition for i in positions]
        size = prod(map(len,cols))
        rows += size
        _limit(rows<=_ROWS)
        spend(size*(len(a.code)+len(b.code)+1))
        for variant in product(*cols):
            values = dict(zip(positions,variant,strict=True))
            x,y = a.observe(0,values),b.observe(1,values)
            if x is None or y is None:
                kind = "excluded" if x is y else "arrived" if x is None else "departed"
            elif x==y or len(symbols)==1 and _unary(x,symbols[0][2])==_unary(y,symbols[0][2]):
                kind = "same"
            elif any(old!=new and _witness(old,new,values,spend)
                     for old,new in zip(x,y,strict=True)):
                kind = "changed"
            else:
                raise Unsupported("unresolved word equality on aligned inputs")
            note(kind,a,b)
    return dict(complete=True,status="solved",alignment="linked-paths",
                comparison="changed" if first else "equal",beforeCases=len(before),afterCases=len(after),
                rows=rows,first=first,**counts)
