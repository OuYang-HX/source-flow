"""Ask whether open text inputs can produce or change a specified word property."""
from hashlib import sha256
import json

from .argument_selection import require_argument
from .argument_sources import ArgumentSources, _CALL, _LANGUAGES, _Limit
from .callers import CallerIndexExhausted, CallerIndexUnavailable
from .component_locals import pending
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved, arguments
from .event_order import _Unknown
from .named_callers import Search
from .snapshot_components import _Snapshot
from .structure import SyntaxIndexExhausted, enclosing, position
from .text_automaton import copy_spec, valid
from .text_components import note
from .word_effects import solve
from .word_routes import LinkedPaths

OPEN = "independent arbitrary finite words including empty at open parameters, identical at repeated reads"
SEQUENCE = "the observer reads all written text arguments in order, with no implicit separators"
_SINGLE = "the observer reads one complete positional text argument"
_DIRECT = "normal completion in the supplied snapshot, direct name-preserving calls and no hidden writes"


def bind(obj):
    from .contracts import _require
    _require(type(obj) is dict and all(type(k) is str for k in obj),"expected a word contract")
    for key,choices in (("selection",("argument","sequence")),("question",("possible","changes"))):
        _require(type(obj.get(key)) is str and obj[key] in choices,"expected a word selection and question")
    if "letters" in obj:
        chars = obj["letters"]
        _require(type(chars) is str and 1<=len(chars)<=16 and len(set(chars))==len(chars)
                 and all(not 0xd800<=ord(ch)<=0xdfff for ch in chars),"expected distinct input symbols")
    if "conditions" in obj:
        _require(type(obj["conditions"]) is str and obj["conditions"] in ("local","lengths","linked"),
                 "expected local, lengths or linked text conditions")
        if obj["conditions"]=="linked":
            _require(obj.get("linkage")=="snapshot","linked conditions require snapshot text linkage")
    if "guardInputs" in obj:
        _require("conditions" in obj and type(obj["guardInputs"]) is str and obj["guardInputs"]=="parameters",
                 "expected parameter guards with local text conditions")
    if "storage" in obj:
        _require(type(obj["storage"]) is str and obj["storage"]=="accumulators",
                 "expected accumulators for local word storage")
    if "writes" in obj:
        _require("storage" in obj and type(obj["writes"]) is str and (obj["writes"]=="local"
                 or obj["writes"]=="snapshot" and obj.get("linkage")=="snapshot"),
                 "expected local or explicitly linked writers on accumulators")
    options = {k:obj[k] for k in ("question","selection","letters","storage","conditions","writes","guardInputs") if k in obj}
    if "linkage" in obj:
        _require(obj["linkage"]=="snapshot" and ("storage" not in obj or "writes" in obj),
                 "expected snapshot text linkage, with an explicit writer scope for accumulators")
        options["linkage"] = "snapshot"
        if "receiver" in obj:
            _require(obj["receiver"]=="qualified","expected a qualified observation")
            options["receiver"] = "qualified"
    if "inputs" in obj:
        _require(obj["inputs"]=="open" and obj.get("model")=="text" and obj["question"]=="changes"
                 and options.get("linkage")=="snapshot" and not {"entry","entryFile","inputMask"} & obj.keys(),
                 "open input discovery requires linked text changes without a named entry")
        options["inputs"] = "open"
    if any(k in obj for k in ("entry","entryFile","inputMask")):
        from .word_influence import options as named
        options.update(named({k:v for k,v in obj.items() if k not in options or k=="question"}))
    if "flags" in obj:
        _require(obj["flags"]=="booleans" and obj.get("joins")=="paths",
                 "expected Boolean controls with joined text paths")
        options["flags"] = "booleans"
    if "joins" in obj:
        _require(obj["joins"]=="paths" and options.get("inputs")=="open" and options.get("conditions")=="linked",
                 "expected joins paths with linked conditions and open text inputs")
        options.update(joins="paths",identity="joint")
    if "identity" in obj:
        _require(type(obj["identity"]) is str and obj["identity"]=="joint" and obj.get("model")=="text"
                 and "conditions" in options and ("inputMask" in options or "inputs" in options) and obj["question"]=="changes",
                 "expected joint text identity with guarded input changes")
        options["identity"] = obj["identity"]
    spec = {k:v for k,v in obj.items() if k not in options}
    if spec=={"model":"text"} and type(spec["model"]) is str:
        _require("inputMask" in options or "inputs" in options,"expected a named entry or open input discovery")
        return {**spec,**options}
    _require(valid(spec),"expected a bounded complete character automaton")
    return {**copy_spec(spec),**options}


def unknown(reason):
    return dict(kind="argument-language",status="unsupported",complete=False,comparison="unknown",
                nodes=[],outcomes=[],assumptions=[],reasons=[reason])


def _slot(slot,lang):
    """Reject visible contradictions of the primitive-text assumption."""
    if slot is None or slot.parent is None:
        raise Unsupported("unresolved text slot")
    parent = slot.parent
    hint = parent.child_by_field_name("type")
    expected = (b"string",)
    if lang=="java":
        if parent.child_by_field_name("dimensions"):
            raise Unsupported("expected scalar text")
        if parent.type=="variable_declarator":
            hint = parent.parent.child_by_field_name("type")
            if hint and hint.text==b"var":
                return
        if hint is None:
            raise Unsupported("missing Java text type")
        expected = (b"String",b"java.lang.String")
    elif lang=="python":
        expected = (b"str",)
    elif lang=="go":
        if parent.type=="expression_list":
            hint = parent.parent.child_by_field_name("type")
        if parent.type=="parameter_declaration" and hint is None:
            raise Unsupported("missing Go text type")
    if hint and hint.text.strip().lstrip(b":").strip() not in expected:
        raise Unsupported("source annotation contradicts the text contract")


class _Words(_Snapshot):
    boundary = current = None
    templates = False

    def literal(self,node,lang):
        if self.templates:
            from .word_templates import FRAGMENTS,candidate
            if node.type in FRAGMENTS:
                return "string"
            if candidate(node,lang):
                return None
        return super().literal(node,lang)

    def visit(self,node,depth,frame=None):
        item = super().visit(node,depth,frame)
        if self.templates:
            from .word_templates import FRAGMENTS
            if node.type in FRAGMENTS:
                self.nodes[item[0]]["fragment"] = True
        return item

    def expand_children(self,node,row,frame):
        if self.templates:
            from .word_templates import candidate,expand
            if candidate(node,self.unit.lang):
                return "text-compose",expand(node,row,self.unit.lang,row["site"]["file"]),frame
        return super().expand_children(node,row,frame)

    def incoming(self,file,unit):
        if self.boundary==(file,unit.node):
            return ()
        found = super().incoming(file,unit)
        if self.boundary and not found:
            raise Unsupported("unbound word outside the declared entry")
        return found

    def writes(self,node):
        refs = super().writes(node)
        slot = self.unit.bindings.declaration(node)
        check = _slot
        if getattr(self,"flags",False):
            from .word_flags import primitive as check
        check(slot,self.unit.lang)
        if self.unit.lang=="python":
            for _,write in refs:
                if write and write!=slot:
                    check(write,self.unit.lang)
        return refs


class _Linked(LinkedPaths,_Words):
    """A snapshot trace with conditions local to each reached caller."""


def _encode(ev,nodes,options,spelling=None):
    columns = {c:i for i,c in enumerate(options["alphabet"])}
    default = len(columns)
    table = options["transitions"]
    width = len(table)
    defaults = 1
    if "_lengthUnit" in options:
        from .word_lengths import width as units, COLUMNS
        unit = options["_lengthUnit"]
        defaults = COLUMNS[unit]
        def column(c):
            return columns[c] if c in columns else default + units(c,unit)-1
    else:
        def column(c):
            return columns.get(c,default)
    indices = ({column(c) for c in options["letters"]}
               if "letters" in options else range(default+defaults))
    generators = sorted({tuple(row[i] for row in table) for i in indices})
    literals = []
    joint = [] if "identity" in options else None
    remaining = 131072
    for node in nodes:
        if node["kind"]!="literal":
            continue
        if node["literalKind"]=="boolean" and "flags" in options:
            continue
        p = node["site"]
        a,b = (p["byteOffset"][k] for k in ("start","end"))
        raw = ev._data[p["file"]][a:b]
        if node.get("fragment") is True:
            text = raw.decode("utf-8")
        elif (node["literalKind"]!="string" or len(raw)<2 or raw[0]!=raw[-1] or raw[:1] not in (b'"',b"'")
                or raw[:1] in raw[1:-1] or any(c in raw for c in (b"\\",b"\r",b"\n",b"\0"))):
            raise Unsupported("expected a plain text literal")
        else:
            text = raw[1:-1].decode("utf-8")
        remaining -= len(raw)*width
        if remaining<0:
            raise Exhausted("word literal work limit exceeded")
        effect = list(range(width))
        if joint is not None:
            joint.append(text)
        for char in text:
            i = column(char)
            effect = [table[s][i] for s in effect]
        literals.append(effect)
    proof = dict(initial=options["initial"],accepting=options["accepting"],
                 generators=list(map(list,generators)),literals=literals)
    if options["model"]=="text":
        from collections import Counter
        # Different characters can induce the same transition. The default
        # class represents at least two symbols in the unrestricted domain.
        available = ([column(c) for c in options["letters"]]
                     if "letters" in options else [*range(default+defaults),*range(default,default+defaults)])
        counts = Counter(tuple(row[i] for row in table) for i in available)
        proof["symbols"] = [min(2,counts[g]) for g in generators]
        if joint is not None:
            from .joint_words import encode
            proof["joint"] = encode(joint,options,column,proof)
            if spelling is not None:
                spelling.extend(joint)
    return proof


def matches(question,result):
    if "influence" in result:
        return any(result["influence"])
    outcomes = result["outcomes"]
    return any(out in ("mixed","always") for out in outcomes) if question=="possible" else "mixed" in outcomes


def trace(callers,file,node,lang,selection,contract,*,pair=False):
    """Trace the selected text roots once, preserving shared caller choices."""
    owner = enclosing(node)
    if lang not in _LANGUAGES or owner is None:
        raise Unsupported("expected a text argument inside an ordinary procedure")
    if lang in ("c","cpp") and "\0" in contract.get("alphabet","")+contract.get("letters",""):
        raise Unsupported("NUL is outside the native text model")
    if selection=="sequence":
        if node.type not in _CALL or node.descendant_count>4096:
            raise Unsupported("expected an entire plain text call")
        args = arguments(node,lang)
        if not 1<=len(args)<=8:
            raise Unsupported("expected one to eight text arguments")
    else:
        args = (node,)
    require_argument(args[0],lang,bound=contract.get("receiver")=="qualified",current=contract.get("receiver")=="exact")
    unit = callers.unit_for(owner,lang)
    model = _Linked if contract.get("conditions")=="linked" else _Words
    query = model(ArgumentSources(callers),file,unit)
    query.search = None
    query.templates = "inputs" in contract
    query.pair_names = [] if pair else None
    if "linkage" in contract:
        from .text_links import Links
        query.text_links = Links(callers,file,unit,flags="flags" in contract,accumulators="storage" in contract)
    entry = None
    if "entry" in contract:
        from .word_influence import attach
        entry = attach(query,contract)
        if query.current:
            query.current.observe(file,node)
    elif not query.text_links:
        query.search = Search(callers)
    query.text_returns = query.direct_names = True
    query.accumulators = "storage" in contract
    if "writes" in contract:
        query.local_writers = True
        if contract["writes"]=="snapshot":
            query.writer_literals = {}
        query.helper_heights = {}
    query.locals_pending = set()
    query.excluded_calls = None
    if selection=="argument":
        query.selected_operand = node
    if contract.get("conditions")=="linked":
        roots = query.trace_linked(args,contract)
    elif "guardInputs" in contract:
        from .word_conditions import trace_with_guards
        roots = trace_with_guards(query,file,unit,args,contract)
    else:
        roots,_ = query.trace_roots(args,True)
    pending(query)
    if query.current:
        query.current.require_local_nodes(query.nodes)
    if entry and query.boundary not in query.owners:
        if not query.text_links or query.open_parameters:
            raise Unsupported("selected word does not reach the declared entry")
        entry["entryPath"] = query.text_links.closed_path(unit,query.boundary[1])
    if "inputs" in contract:
        entry = dict(inputs="open")
        if "flags" in contract:
            entry["flags"] = "booleans"
    return query,unit,args,roots,entry


def describe(callers,file,node,lang,*,contract,alignment=None):
    selection,question = contract["selection"],contract["question"]
    try:
        query,unit,args,roots,entry = trace(callers,file,node,lang,selection,contract,pair=alignment is not None)
        target = {}
        if contract.get("receiver")=="qualified":
            from .text_targets import attach
            target = attach(args[0],unit,sequence=selection=="sequence")
        options,guards = contract,None
        text = contract["model"]=="text"
        if text:
            from . import word_identity
            options = dict(contract,alphabet="",initial=0,transitions=[[0]],accepting="0")
        if contract.get("conditions")=="linked":
            options,guards = query.linked_guards(options,lang)
        elif "conditions" in contract:
            from .word_conditions import extend
            options,guards = extend(query,file,unit,args[0].parent.parent,options)
        from .word_templates import validate
        compositions = validate(query.nodes,lang) if query.templates else []
        spelling = [] if alignment is not None else None
        proof = _encode(callers.ev,query.nodes,options,spelling)
        solver = word_identity.solve if text else solve
        result = solver(query.nodes,roots,proof,guards=guards,entry=entry)
    except (Exhausted,CallerIndexExhausted,IndexLimit,SyntaxIndexExhausted,_Limit,RecursionError) as exc:
        return dict(unknown(str(exc) or "word graph limit exceeded"),status="exhausted")
    except UnicodeError:
        return unknown("expected Unicode text")
    except (Unsupported,CallerIndexUnavailable,Unresolved,_Unknown) as exc:
        return unknown(str(exc) or "unsupported word graph")
    policy = sha256(json.dumps(contract,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    extra,notes = {},[]
    if compositions:
        from .word_templates import NOTE as template_note
        notes.append(template_note)
        extra["compositions"] = compositions
    if text:
        notes.append(word_identity.NOTE)
        if "joins" in contract:
            from .word_branches import NOTE as branch_note
            extra["joins"] = "paths"
            notes.append(branch_note)
        if "identity" in contract:
            from .joint_words import NOTE as joint_note
            from .shape_schema import digest
            extra.update(identity="joint",identityTag=digest([proof,guards,roots,policy]))
            notes.append(joint_note)
    if "flags" in contract:
        from .word_flags import NOTE as flag_note
        notes.append(flag_note)
    if "inputs" in contract:
        from .open_words import NOTE
        extra.update(entry)
        notes.append(NOTE)
    elif entry:
        from .word_influence import NOTE
        extra.update(entry)
        notes.append(NOTE)
        if query.current:
            query.current.evidence(extra,notes)
    if guards is not None:
        from .word_conditions import NOTE,evidence
        if contract["conditions"]=="linked":
            from .word_routes import NOTE
        evidence(contract,extra,notes)
        extra.update(conditions=contract["conditions"],guards=guards)
        if contract["conditions"]=="lengths" or "_lengthUnit" in options:
            from .word_lengths import describe as lengths
            lengths(lang,extra,notes)
        notes.append(NOTE)
    if query.accumulators:
        from .accumulator_origins import assumption
        extra.update(storage="accumulators",returns="text")
        notes.append(assumption(lang))
        if query.local_writers:
            from .accumulator_writes import NOTE
            if contract["writes"]=="snapshot":
                from .accumulator_writes import SNAPSHOT as NOTE
            extra.update(writes=contract["writes"])
            notes.append(NOTE)
    data = dict(result,**extra,kind="argument-language",scope="snapshot-return-components",status="solved",
                selection=selection,question=question,complete=True,reasons=[],model=contract["model"],policy=policy,
                comparison="present" if matches(question,result) else "absent",
                proof=proof,site=dict(file=file,**position(node)),root=0,roots=list(roots),nodes=query.nodes,
                invocations=query.invocations,indexUsed=query.indexed,openParameters=query.open_parameters,
                assumptions=[_DIRECT,note(lang),OPEN,SEQUENCE if selection=="sequence" else _SINGLE,
                             "only the supplied input symbols" if "letters" in contract else "all ordinary text symbols"]+notes)
    if query.text_links:
        from .text_links import NOTE as linked_note, tag
        if lang in ("c","cpp","rust"):
            from .native_text_links import NOTE as linked_note
        data["linkage"] = "snapshot"
        data["assumptions"][:2] = ["normal completion in the explicitly supplied module scope",linked_note]
        if target:
            from .range_targets import NOTE
            data.update(target)
            data["assumptions"].append(NOTE)
        data["linkTag"] = tag(data)
    if alignment is not None:
        alignment((options,spelling,query.pair_names,lang))
    return data


def check(f,side,path,*,paired=False):
    from .review_inputs import _graph, _site
    from .review_queue import _clear

    fail = "unverified",None
    if not paired and f.get("comparison")=="present":
        return "match",None
    site,choice,q = f.get("site"),f.get("selection"),f.get("question")
    roots,nodes = f.get("roots"),f.get("nodes")
    key = f.get("policy")
    if (f.get("comparison") not in ("absent","present") or f.get("model") not in ("dfa","text") or f.get("kind")!="argument-language"
            or f.get("scope")!="snapshot-return-components" or choice not in ("sequence","argument")
            or q not in ("changes","possible") or not _site(site) or site["file"]!=path
            or site["byteOffset"]!=side.get("byteOffset") or site["line"]!=side.get("line")
            or type(key) is not str or len(key)!=64 or not all(c in "0123456789abcdef" for c in key)
            or type(roots) is not list or type(nodes) is not list or not 1<=len(roots)<=8
            or not all(type(k) is int and 0<=k<len(nodes) and _clear(nodes[k]) for k in roots)
            or roots[0]!=0 or OPEN not in f["assumptions"]
            or ("linkage" not in f and _DIRECT not in f["assumptions"])
            or type(f.get("repeated")) is not list or not all(type(x) is int for x in f["repeated"])
            or not all(type(f.get(k)) is int for k in ("combinations","transformations","callerCases"))):
        return fail
    if "storage" in f or "returns" in f:
        from .accumulator_origins import NOTE, assumption
        if (f.get("storage")!="accumulators" or f.get("returns")!="text"
                or (NOTE in f["assumptions"])==(assumption("go") in f["assumptions"])):
            return fail
    if choice=="sequence":
        end = site["byteOffset"]["start"]
        for i in roots:
            point = nodes[i].get("site")
            if (not _site(point) or point["file"]!=path or point["byteOffset"]["start"]<=end
                    or point["byteOffset"]["end"]>=site["byteOffset"]["end"]):
                return fail
            end = point["byteOffset"]["end"]
        if SEQUENCE not in f["assumptions"] or side.get("matchByteOffset")!=site["byteOffset"]:
            return fail
    elif roots!=[0] or _SINGLE not in f["assumptions"] or nodes[0].get("site")!=site:
        return fail
    from .word_conditions import proof_roots
    all_roots = proof_roots(f,roots)
    if (all_roots is None or not _site(nodes[0].get("site"))
            or _graph(f,path,nodes[0]["site"]["byteOffset"],dependency=True,roots=all_roots,
                      agreement=f.get("joins")=="paths")):
        return fail
    if f.get("receiver")=="qualified" or "observer" in f:
        from .text_targets import target_key
        if f.get("linkage")!="snapshot" or f["observer"]["language"]!=side.get("language"):
            return fail
        key = key,target_key(f)
    elif "receiver" in f or "receiverSite" in f or side.get("language")=="java":
        from .current_instance import valid as valid_receiver
        if not valid_receiver(f,side,path):
            return fail
    entry = None
    if any(k in f for k in ("inputs","origins","variableMasks","jointOnly")):
        from .open_words import NOTE
        if (f.get("inputs")!="open" or f.get("model")!="text" or q!="changes"
                or f.get("linkage")!="snapshot" or NOTE not in f["assumptions"]
                or {"entry","parameters","entryPath","inputMask"} & f.keys()):
            return fail
        entry = dict(inputs="open")
        if "flags" in f or "booleanMask" in f:
            from .word_flags import NOTE as flag_note
            if (f.get("flags")!="booleans" or f.get("joins")!="paths"
                    or type(f.get("booleanMask")) is not int or flag_note not in f["assumptions"]):
                return fail
            entry["flags"] = "booleans"
    elif any(k in f for k in ("entry","parameters","inputMask","usedMask","influence","fixedCases")):
        from .word_influence import validate
        if not validate(f):
            return fail
        entry = f
    guards = None
    if any(k in f for k in ("conditions","guards","feasible","guardTests")):
        from .word_conditions import NOTE
        if f.get("conditions")=="linked":
            from .word_routes import LEGACY_NOTE, NOTE
            if NOTE not in f["assumptions"] and all(nodes[k]["kind"] in ("parameter","incoming-parameter")
                                                     for k in all_roots[len(roots):]):
                NOTE = LEGACY_NOTE
            if f.get("linkage")!="snapshot" or f.get("guardInputs")!="parameters":
                return fail
        if (f.get("conditions") not in ("local","lengths","linked") or type(f.get("guards")) is not dict
                or ("routes" in f["guards"])!=(f.get("conditions")=="linked")
                or not all(type(f.get(k)) is int for k in ("feasible","guardTests"))
                or NOTE not in f["assumptions"]):
            return fail
        guards = f["guards"]
    try:
        # Replay the representation that supplied the counts. Earlier receipts
        # used full transformations on every guarded input.
        proof = f.get("proof")
        if not isinstance(proof,dict):
            return fail
        if "identity" in f or "joint" in proof or "identityTag" in f:
            from .joint_words import NOTE as joint_note
            from .shape_schema import digest
            if (f.get("identity")!="joint" or f["model"]!="text" or guards is None
                    or "joint" not in proof or joint_note not in f["assumptions"]
                    or f.get("identityTag")!=digest([proof,guards,roots,f["policy"]])):
                return fail
        has_flow = bool(guards and any("flow" in s for s in guards.get("routes",[])))
        if has_flow or "joins" in f:
            from .word_branches import NOTE as branch_note
            if (not has_flow or f.get("joins")!="paths" or f.get("inputs")!="open"
                    or f.get("identity")!="joint" or branch_note not in f["assumptions"]):
                return fail
        if "compositions" in f or any(n.get("kind")=="text-compose" or "fragment" in n for n in nodes):
            from .word_templates import NOTE as template_note,validate
            if (f.get("inputs")!="open" or template_note not in f["assumptions"] or not f.get("compositions")
                    or validate(nodes,side["language"])!=f["compositions"]):
                return fail
        if f["model"]=="text":
            from . import word_identity
            if (entry is None or word_identity.NOTE not in f["assumptions"]
                    or type(f.get("cardinality")) is not list
                    or not all(type(x) is int for x in f["cardinality"])):
                return fail
            result = word_identity.solve(nodes,roots,f.get("proof"),guards=guards,entry=entry)
            if "controlCalls" in f and (type(f["controlCalls"]) is not int or "controlCalls" not in result):
                return fail
        else:
            if "cardinality" in f:
                return fail
            result = solve(nodes,roots,f.get("proof"),guards=guards,project="projectedStates" in f,entry=entry)
        if guards or "lengthUnit" in f:
            from .word_lengths import validate as validate_lengths
            if not guards or not validate_lengths(f,side["language"],guards["tests"]):
                return fail
        if guards and "routes" in guards:
            observed = guards["routes"][-1]["call"]
            if (observed["file"]!=path or choice=="sequence" and observed!=site
                    or "observer" in f and observed!=dict(f["observer"]["call"],file=path)):
                return fail
        elif guards and any(t["site"]["file"]!=path or
                          t["site"]["byteOffset"]["end"]>site["byteOffset"]["start"]
                          or nodes[t["node"]]["site"]["file"]!=path for t in guards["tests"]):
            return fail
    except (Exhausted,Unsupported,RecursionError,KeyError,TypeError,IndexError,AttributeError):
        return fail
    if (("projectedStates" in f and (type(f["projectedStates"]) is not int or "projectedStates" not in result))
            or any(f.get(k)!=v for k,v in result.items()) or matches(q,result)!=(f["comparison"]=="present")):
        return fail
    if "inputs" in f:
        from .shape_schema import digest
        if digest({k:f[k] for k in result})!=digest(result):
            return fail
        return None,(key,choice,q,"open",f["model"])
    boundary = (entry["entry"]["file"],len(entry["parameters"]),entry["inputMask"]) if entry else None
    return None,(key,choice,q,boundary,f["model"])
