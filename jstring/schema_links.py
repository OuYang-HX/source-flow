"""Bounded, document-local schema pointers with no URI or file resolver."""
import re

from .shape_schema import DEPTH, GROUPS, SINGLE, limit, need

# Plain URI-fragment characters. Percent escapes and resource identifiers
# deliberately stay outside the source-only contract.
_FRAGMENT = re.compile(r"#/[a-zA-Z0-9._~!$&'()*+,;=:@/?-]*")
_MAPS = ("$defs","properties","dependentSchemas")


def definitions(entries, replay):
    need(type(entries) is dict)
    if replay:
        need(entries.keys()=={"d"+str(i) for i in range(len(entries))})
    for i,(key,v) in enumerate(sorted(entries.items())):
        yield key if replay else "d"+str(i),v


def _resolve(ref, raw, root, fields, replay):
    """Walk only schema-valued positions. Never interpret const/default as a rule."""
    need(type(ref) is str and _FRAGMENT.fullmatch(ref), "expected a local schema pointer")
    tokens = ref[2:].split("/")
    limit(len(tokens)<=DEPTH*2)
    path = []
    target = root
    pos = 0
    while pos<len(tokens):
        key = tokens[pos]
        pos += 1
        need(type(raw) is dict and key in raw)
        path.append(key)
        if key in _MAPS:
            need(pos<len(tokens))
            token = tokens[pos]
            pos += 1
            need(not re.search(r"~(?![01])",token))
            name = token.replace("~1","/").replace("~0","~")
            need(name in raw[key],"missing local schema target")
            if key=="$defs":
                slot = name if replay else "d"+str(sorted(raw[key]).index(name))
            else:
                slot = fields[name]
            raw,target = raw[key][name],target[key][slot]
            path.append(slot)
        elif key in GROUPS:
            need(pos<len(tokens) and re.fullmatch(r"0|[1-9][0-9]{0,2}",tokens[pos]))
            i = int(tokens[pos])
            pos += 1
            need(i<len(raw[key]))
            raw,target = raw[key][i],target[key][i]
            path.append(str(i))
        else:
            need(key in SINGLE)
            raw,target = raw[key],target[key]
    return "#/"+"/".join(path),target


def connect(pending, raw, root, fields, replay):
    """Link each target once. The report contains anonymous paths, never a cyclic tree."""
    links = {}
    for node,ref in pending:
        path,target = _resolve(ref,raw,root,fields,replay)
        node["$ref"] = path
        links[path] = target
    seen,active = {},set()

    def visit(rule,level):
        limit(level<=DEPTH)
        if type(rule) is bool:
            return 0
        key = id(rule)
        need(key not in active,"cyclic local schema reference")
        if key in seen:
            return seen[key]
        active.add(key)
        depth = 0
        for field,value in rule.items():
            if field in _MAPS or field=="patternProperties":
                children = value.values()
            elif field in GROUPS:
                children = value
            elif field in SINGLE:
                children = (value,)
            elif field=="$ref":
                children = (links[value],)
            else:
                continue
            for child in children:
                depth = max(depth,1+visit(child,level+1))
        active.remove(key)
        limit(depth<=DEPTH)
        seen[key] = depth
        return depth

    visit(root,0)
    return links
