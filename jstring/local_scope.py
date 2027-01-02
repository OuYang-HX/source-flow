"""Find the smallest explicit block containing all accesses to a local binding."""
import re

from .arguments import _at
from .decision_errors import Exhausted,Unsupported
from .name_checks import _ECMA
from .predicates import declared,parts
from .range_program import need
from .shape_schema import digest
from .structure import position


LANGS = _ECMA | {"java","c","cpp","rust","go","python"}
_BLOCKS = {"block","statement_block","compound_statement","constructor_body"}
_DECL = {"local_variable_declaration","lexical_declaration","declaration","short_var_declaration",
         "var_declaration","let_declaration","assignment"}
_LOOPS = {"while_statement","for_statement","do_statement","enhanced_for_statement","for_in_statement",
          "for_expression","while_expression","loop_expression","for_range_loop"}
NOTES = ["direct reads and writes by lexical binding, including structurally unreachable accesses",
         "ordinary source blocks, no hidden accesses, captures or implicit control transfers"]
NARROW = "plain scalar literal initialization and a nested block without a repeated entry or name collision"
CONFINED = "structural containment only, including languages without block-scoped assignments"


def bind(obj):
    from .contracts import _require
    _require(type(obj) is dict and obj.keys()<={"selection","property"} and obj.get("property") in ("narrower","confined")
             and obj.get("selection","declaration") in ("declaration","binding"),
             "expected narrower or confined at a declaration or binding")
    return dict(property=obj["property"],selection=obj.get("selection","declaration"))


def unknown(reason):
    return dict(kind="local-scope",scopeStatus="unknown",complete=False,status="unsupported",
                comparison="unknown",reasons=[reason],assumptions=[])


def _limit(ok):
    if not ok:
        raise Exhausted("local scope evidence limit exceeded")


def _need(ok):
    need(ok,"expected one unambiguous block-local declaration and subsequent direct accesses")


def _statement(slot):
    current = slot
    for _ in range(6):
        if current is None:
            break
        if current.type in _DECL:
            return current
        current = current.parent
    return None


def _initializer(slot,stmt):
    parent = slot.parent
    if stmt.type=="short_var_declaration":
        right = stmt.child_by_field_name("right")
    elif stmt.type=="assignment":
        return stmt.child_by_field_name("right")
    else:
        right = parent.child_by_field_name("value")
    if right and right.type=="expression_list":
        _need(right.named_child_count==1)
        right = right.named_child(0)
    return right


def _plain(slot,value,lang):
    kind = declared(slot,lang)
    signed = value.type in ("unary_expression","unary_operator")
    if signed:
        tokens = parts(value)
        _need(len(tokens)==2 and tokens[0].type in ("+","-"))
        value = tokens[1]
    _limit(value.end_byte-value.start_byte<=1024)
    numeric = value.type in ("number","int_literal","decimal_integer_literal","integer_literal","number_literal")
    if lang in _ECMA:
        hint = slot.parent.child_by_field_name("type")
        if hint and hint.text.lstrip(b":").strip()!=(b"number" if numeric else b"boolean"):
            return False
    if lang=="java":
        modifiers = slot.parent.parent.child(0)
        if modifiers.type=="modifiers" and modifiers.text.strip()!=b"final":
            return False
    if numeric:
        return kind in ("integer","dynamic","infer") and bool(re.fullmatch(rb"[0-9][0-9_]*",value.text))
    return not signed and value.type in ("true","false") and kind in ("dynamic","infer","boolean")


def _collect(unit,node,policy):
    lang,b = unit.lang,unit.bindings
    _limit(not b.exhausted and unit.node.descendant_count<=4096)
    _need(lang in LANGS and not b.issues and not unit.node.has_error)
    narrow = policy["property"]=="narrower"
    need(not narrow or lang!="python","Python branch blocks do not declare a lexical variable scope")
    selected = b.declaration(node) if policy["selection"]=="binding" else None
    if policy["selection"]=="binding":
        _need(selected is not None)
    candidates = []
    for slot,kind,reads,writes in b.references():
        if kind!="local":
            continue
        stmt = _statement(slot)
        if stmt and (slot==selected if selected is not None else
                     (stmt.start_byte,stmt.end_byte)==(node.start_byte,node.end_byte)):
            candidates.append((slot,stmt,reads,writes))
    _need(len(candidates)==1)
    slot,stmt,reads,writes = candidates[0]
    locals_ = {d:(name,scope) for d,name,scope,_ in b.locals_in_order()}
    name,scope = locals_[slot]
    _need(scope.type in _BLOCKS and sum(_statement(d)==stmt for d in locals_)==1)
    origin = stmt.parent
    if origin.type in ("statement_list","expression_statement"):
        origin = origin.parent
    _need(lang=="python" or origin==scope)
    value = _initializer(slot,stmt)
    _need(value and slot.end_byte<=value.start_byte and slot in writes)
    if narrow:
        need(_plain(slot,value,lang),"expected a plain local scalar literal")
    reads,writes = set(reads),set(writes)-{slot}
    _need(reads)
    _limit(len(reads|writes)<=128)
    occupied = {owner for d,(label,owner) in locals_.items() if label==name and d!=slot}
    ids = {scope:0}
    blocks = [dict(site=position(scope),parent=None,repeat=False,collision=False)]
    events = []
    for use in sorted(reads|writes,key=lambda p:p.start_byte):
        _need(stmt.end_byte<=use.start_byte)
        chain,cur = [],use.parent
        while cur!=scope:
            _limit(len(chain)<96)
            _need(cur is not None)
            chain.append(cur)
            cur = cur.parent
        parent,repeat = 0,False
        for item in reversed(chain):
            repeat |= item.type in _LOOPS
            if item.type not in _BLOCKS:
                continue
            if item not in ids:
                _limit(len(ids)<128)
                ids[item] = len(blocks)
                blocks.append(dict(site=position(item),parent=parent,repeat=repeat,collision=item in occupied))
            parent,repeat = ids[item],False
        mode = "update" if use in reads and use in writes else "read" if use in reads else "write"
        events.append(dict(site=position(use),mode=mode,block=parent))
    return dict(definition=position(slot),binding=digest([name]),statement=position(stmt),
                initializer=position(value),blocks=blocks,accesses=events)


def _span(p):
    return p["byteOffset"]["start"],p["byteOffset"]["end"]


def replay(f,path):
    from .review_observations import _point
    policy = bind(f["policy"])
    blocks,events = f["blocks"],f["accesses"]
    _need(type(blocks) is list and 1<=len(blocks)<=128 and type(events) is list and 1<=len(events)<=128)
    chains,ends,stack = [],[],[]
    prior = -1
    for i,row in enumerate(blocks):
        parent,site = row["parent"],row["site"]
        _need(_point(site,path) and type(row["repeat"]) is bool and type(row["collision"]) is bool)
        lo,hi = _span(site)
        _need(lo>prior)
        prior = lo
        while stack and ends[stack[-1]]<=lo:
            stack.pop()
        if i:
            _need(stack and type(parent) is int and stack[-1]==parent and hi<=ends[parent])
        else:
            _need(parent is None and not row["repeat"] and not row["collision"])
        stack.append(i)
        chains.append(tuple(stack))
        ends.append(hi)
    stmt,slot,init = f["statement"],f["definition"],f["initializer"]
    _need(all(_point(p,path) for p in (stmt,slot,init)))
    a,z = _span(stmt)
    # Python's indentation blocks start at the first child token.
    _need(_span(blocks[0]["site"])[0]<=a<=_span(slot)[0]<_span(slot)[1]<=_span(init)[0]
          <_span(init)[1]<=z<=ends[0])
    prior = z
    common,seen,reads,writes = set(range(len(blocks))),set(),0,0
    for e in events:
        i,site,mode = e["block"],e["site"],e["mode"]
        _need(type(i) is int and 0<=i<len(blocks) and _point(site,path) and mode in ("read","write","update"))
        lo,hi = _span(site)
        _need(prior<=lo)
        prior = hi
        containing = tuple(k for k,block in enumerate(blocks) if _span(block["site"])[0]<=lo and hi<=ends[k])
        _need(containing==chains[i])
        common.intersection_update(containing)
        seen.update(containing)
        reads += mode!="write"
        writes += mode!="read"
    _need(len(seen)==len(blocks) and reads and common)
    target = max(common)
    if target and policy["property"]=="narrower":
        eligible = 0
        for k in chains[target][1:]:
            if blocks[k]["repeat"] or blocks[k]["collision"]:
                break
            eligible = k
        need(eligible,"a repeated block or a shadowing declaration prevents a narrower scope proof")
        target = eligible
    return dict(scopeStatus=policy["property"] if target else "current",
                comparison="present" if target else "absent",depth=len(chains[target])-1,
                region=blocks[target]["site"],first=events[0]["site"],last=events[-1]["site"],
                reads=reads,writes=writes)


def _tag(f):
    return digest([f[k] for k in ("site","policy","binding","statement","definition","initializer",
                                 "blocks","accesses")])


def describe(flow,file,node,unit,*,contract):
    try:
        proof = _collect(unit,node,contract)
        f = dict(**proof,site=_at(file,node),policy=contract,kind="local-scope",status="solved",
                 complete=True,reasons=[],assumptions=NOTES+[NARROW if contract["property"]=="narrower" else CONFINED])
        f.update(replay(f,file))
        f["scopeTag"] = _tag(f)
        return f
    except Unsupported as exc:
        return unknown(str(exc))
    except (Exhausted,RecursionError) as exc:
        return dict(unknown(str(exc) or "scope nesting limit exceeded"),status="exhausted")


def check(f,side,path):
    from .review_inputs import _site
    if f.get("comparison")=="present":
        return "nested-use",None
    try:
        policy = bind(f["policy"])
        narrow = policy["property"]=="narrower"
        at = f["site"]
        _need(side["language"] in LANGS and (not narrow or side["language"]!="python")
              and _site(at) and at["file"]==path and at["line"]==side["line"]
              and at["byteOffset"]==side["byteOffset"] and f["policy"]==policy
              and f["assumptions"]==NOTES+[NARROW if narrow else CONFINED]
              and type(f["binding"]) is str and re.fullmatch("[a-f0-9]{64}",f["binding"])
              and f["scopeTag"]==_tag(f))
        locations = [f["statement"]] if policy["selection"]=="declaration" else [
            f["definition"],*(e["site"] for e in f["accesses"])]
        _need(any(at==dict(p,file=path) for p in locations))
        answer = replay(f,path)
        _need(answer["comparison"]=="absent" and digest(answer)==digest({k:f[k] for k in answer}))
        return None,(policy,f["binding"])
    except (ValueError,KeyError,IndexError,AttributeError,TypeError,RecursionError):
        return "unverified",None
