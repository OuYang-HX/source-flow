"""Decode plain text interpolation by AST operands, preserving written order."""
from .arguments import _at
from .decision_errors import Exhausted,Unsupported
from .name_checks import _ECMA

NOTE = ("plain primitive text interpolation and Java String.concat in written order, "
        "no format hooks, conversions, tagged templates or escaping")
FRAGMENTS = {"string_content","string_fragment"}


def _need(ok):
    if not ok:
        raise Unsupported("expected plain text interpolation or String.concat")


def candidate(node,lang):
    if node.type=="template_string":
        return lang in _ECMA
    if node.type=="string" and lang=="python":
        opening = node.child(0)
        return opening is not None and opening.type=="string_start" and b"f" in opening.text.lower()
    if node.type=="method_invocation" and lang=="java":
        name = node.child_by_field_name("name")
        return name is not None and name.text==b"concat" and node.child_by_field_name("object") is not None
    return False


def expand(node,row,lang,file):
    if node.child_count>34 or node.end_byte-node.start_byte>8192:
        raise Exhausted("text composition limit exceeded")
    if lang=="java":
        from .accumulator_origins import _member
        left,key,args = _member(node,lang)
        _need(key==b"concat" and len(args)==1)
        row["form"] = "concat"
        return [(left,None),(args[0],None)]
    python = lang=="python"
    items = node.children
    _need(len(items)>=2 and not node.has_error)
    if python:
        _need(items[0].text.lower() in (b'f"',b"f'") and items[-1].text==items[0].text[-1:])
        row["form"] = "f-string"
    else:
        _need(items[0].type==items[-1].type=="`"
              and not (node.parent and node.parent.type=="call_expression"))
        row["form"] = "template"
    row["pieces"] = []
    result = []
    for value in items[1:-1]:
        literal = value.type==("string_content" if python else "string_fragment")
        if literal:
            _need(not value.child_count and not any(c in value.text for c in (b"\\",b"\r",b"\n",b"\0")))
            part = value
        else:
            _need(value.type==("interpolation" if python else "template_substitution"))
            bits = value.children
            _need(len(bits)==3 and bits[0].type==("{" if python else "${") and bits[2].type=="}"
                  and bits[1].is_named and not bits[1].is_extra)
            part = bits[1]
        row["pieces"].append(dict(site=_at(file,value),literal=literal))
        result.append((part,None))
    return result


def validate(nodes,lang):
    """Check a contiguous partition of each template, including both delimiters."""
    from .review_inputs import _site
    from .word_branches import _inside
    fragments,used,forms = set(),set(),set()
    for i,node in enumerate(nodes):
        if "fragment" in node:
            _need(node["fragment"] is True and node.get("kind")=="literal" and node["literalKind"]=="string")
            fragments.add(i)
        if node.get("kind")!="text-compose":
            continue
        kind,site,refs = node["form"],node["site"],node["edges"]
        _need(type(refs) is list and len(refs)<=32 and _site(site))
        forms.add(kind)
        lo,hi = (site["byteOffset"][s] for s in ("start","end"))
        if kind=="concat":
            _need(lang=="java" and len(refs)==2 and "pieces" not in node)
            a,b = [nodes[e["to"]]["site"] for e in refs]
            _need(_inside(site,a) and _inside(site,b) and a["byteOffset"]["start"]==lo
                  and a["byteOffset"]["end"]<b["byteOffset"]["start"] and b["byteOffset"]["end"]<hi)
            continue
        python = kind=="f-string"
        _need(python and lang=="python" or kind=="template" and lang in _ECMA)
        pieces = node["pieces"]
        _need(type(pieces) is list and len(pieces)==len(refs))
        cursor = lo+(2 if python else 1)
        for item,edge in zip(pieces,refs,strict=True):
            part,key = item["site"],edge["to"]
            target = nodes[key]["site"]
            _need(_inside(site,part) and cursor==part["byteOffset"]["start"] and _inside(part,target))
            cursor = part["byteOffset"]["end"]
            if item["literal"] is True:
                _need(target==part and key not in used)
                used.add(key)
            else:
                _need(item["literal"] is False and part["byteOffset"]["start"]+(1 if python else 2)
                      <=target["byteOffset"]["start"] and target["byteOffset"]["end"]<cursor)
        _need(cursor==hi-1)
    _need(fragments==used)
    return sorted(forms)
