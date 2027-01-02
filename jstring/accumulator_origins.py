"""Fresh local text collections with explicit identity, sharing and rebinding."""
from .argument_sources import _CALL, _at
from .decision_errors import Exhausted, Unsupported
from .guard_values import UnmodeledCondition
from .name_checks import _ECMA, _TS, _check, _name
from .model import children, text
from .scalar import _parts as parts
from .text_locals import _declaration
from .ticket_returns import _binding, _one

NOTE = ("fresh local StringBuilder, list or array, ordinary text elements and standard methods, "
        "no implicit calls or escapes, straight-line prefix through materialization")
LANGS = _ECMA | {"java","python","go"}
_SHAPE = "expected isolated direct local text accumulation"
_LIMIT = "local text accumulation limit exceeded"
_OBJECTS, _STATEMENTS, _TERMS = 8, 48, 32


def assumption(lang):
    if lang == "go":
        return ("fresh local zero-value strings.Builder, direct WriteString and String only, "
                "ordinary text, no copies or escapes, straight-line prefix through materialization")
    return NOTE


def _member(call, lang):
    _check(call.type in _CALL, _SHAPE)
    args = call.child_by_field_name("arguments")
    if lang == "java":
        owner = call.child_by_field_name("object")
        key = call.child_by_field_name("name")
        _check(owner and key and args and children(call) == [owner,key,args], _SHAPE)
    else:
        fn = call.child_by_field_name("function")
        _check(fn and args and parts(call)==[fn,args]
               and fn.type in {"member_expression","attribute","selector_expression"}, _SHAPE)
        items = parts(fn)
        _check(len(items)==3 and items[1].type==".", _SHAPE)
        owner, _, key = items
    return owner,key.text,children(args)


def candidate(node):
    fn = node.child_by_field_name("function")
    return node.child_by_field_name("object") is not None or (
        fn is not None and fn.type in {"member_expression","attribute","selector_expression"})


def materializes(query,node):
    if not candidate(node):
        return False
    if not query.text_links:
        return True
    # A linked imported helper can also be a qualified call. Only the
    # explicitly modelled read on a local receiver can consume storage.
    owner,method,_ = _member(node,query.unit.lang)
    if query.unit.lang=="python":
        return owner.type=="string" and method==b"join"
    return (method=={"java":b"toString","go":b"String"}.get(query.unit.lang,b"join")
            and owner.type=="identifier" and query.unit.bindings.declaration(owner) is not None)


def _receiver(call, lang):
    obj, method, args = _member(call,lang)
    if lang == "java":
        _check(method == b"toString" and not args, _SHAPE)
    elif lang == "go":
        _check(method == b"String" and not args, _SHAPE)
    elif lang == "python":
        _check(obj.type=="string" and obj.text in (b'""', b"''") and method==b"join"
               and len(args)==1, _SHAPE)
        obj = args[0]
    else:
        _check(method==b"join" and len(args)==1 and args[0].type=="string"
               and args[0].text in (b'""', b"''"), _SHAPE)
    _check(obj.type=="identifier",_SHAPE)
    return obj


def _body(unit):
    body = unit.node.child_by_field_name("body")
    _check(body, _SHAPE)
    return _one(body) if unit.lang == "go" else body


def _focus(unit, call, *, linked=False):
    # Demand a standalone read. Calls in other operands of the same
    # statement could mutate the object before its contents are read.
    body = _body(unit)
    value = call
    while value.parent and value.parent.type=="parenthesized_expression":
        value = value.parent
    parent = value.parent
    if parent and parent.type in {"arguments","argument_list"}:
        outer = parent.parent
        _check(outer and outer.type in _CALL and children(parent)==[value], _SHAPE)
        fn = outer.child_by_field_name("name" if unit.lang=="java" else "function")
        plain = fn and fn.type=="identifier" and children(outer)==[fn,parent]
        if linked and not plain:
            # The caller index or qualified observer has already resolved
            # this single-operand call. Never evaluate a receiver expression.
            receiver,_,args = _member(outer,unit.lang)
            _check(receiver.type=="identifier" and args==[value],_SHAPE)
        else:
            _check(plain,_SHAPE)
        parent = outer.parent
    if unit.lang == "go" and parent and parent.type == "expression_list":
        stmt = parent.parent
        _check(stmt and _declaration(stmt,unit.lang)[1]==value, _SHAPE)
    elif parent and parent.type in {"variable_declarator","assignment"}:
        stmt = parent.parent
        _check(stmt and _declaration(stmt,unit.lang)[1]==value, _SHAPE)
    elif parent and parent.type=="assignment_expression":
        tokens = parts(parent)
        stmt = parent.parent
        _check(stmt and stmt.type=="expression_statement" and _one(stmt)==parent
               and len(tokens)==3 and tokens[1].type=="=" and tokens[2]==value
               and tokens[0].type=="identifier",_SHAPE)
    else:
        _check(parent and parent.type in {"expression_statement","return_statement"},_SHAPE)
        stmt = parent
    _check(body and stmt.parent==body,_SHAPE)
    return stmt


class _Prefix:
    def __init__(self, query):
        self.unit = query.unit
        self.lang = query.unit.lang
        self.slots = {p:None for p in query.formals}
        self.fixed = set(query.formals)
        self.history = []
        self.paths = {}
        self.term_owners = {}
        self.values = []
        self.snapshots = {}
        self.cursor = 0
        self.rows = children(_body(self.unit))

    def slot(self,node):
        key = _name(node)
        _binding(key,self.lang)
        slot = self.unit.bindings.declaration(node)
        _check(slot is not None and slot.start_byte <= node.start_byte,_SHAPE)
        return slot

    def current(self,node):
        slot = self.slot(node)
        _check(slot in self.slots,_SHAPE)
        return self.slots[slot]

    def scalar(self,node,depth=0):
        if depth>32:
            raise Exhausted(_LIMIT)
        self.q.spend()
        if node.type=="identifier":
            _check(self.current(node) is None,_SHAPE)
            slot = self.slot(node)
            if slot in self.q.formals and self.lang in _TS | {"java","go"}:
                hint = slot.parent.child_by_field_name("type")
                if self.lang=="go":
                    _check(hint and hint.type=="type_identifier" and hint.text==b"string", _SHAPE)
                elif self.lang=="java":
                    _check(hint and hint.text in (b"String", b"java.lang.String")
                           and not slot.parent.child_by_field_name("dimensions"), _SHAPE)
                else:
                    _check(not hint or hint.text.lstrip(b":").strip()==b"string", _SHAPE)
        elif node.type=="parenthesized_expression":
            self.scalar(_one(node),depth+1)
        elif node.type in {"binary_expression","binary_operator"}:
            seq = parts(node)
            _check(len(seq)==3 and seq[1].type=="+",_SHAPE)
            self.scalar(seq[0],depth+1)
            self.scalar(seq[2],depth+1)
        else:
            _check(self.q.literal(node,self.lang)=="string",_SHAPE)

    def create(self,expr):
        if self.lang == "java" and expr.type=="object_creation_expression":
            typ,args = (expr.child_by_field_name(key) for key in ("type","arguments"))
            _check(typ and args and children(expr)==[typ,args] and len(children(args))<=1,_SHAPE)
            symbols = self.q.callers.resolver._index("java")
            _check(not symbols._incomplete, "incomplete Java declaration context")
            owner = symbols.owner(self.q.file,expr)
            _check(not isinstance(owner,str) and symbols.is_jdk_builder(owner,text(typ)),_SHAPE)
            return children(args)
        if (self.lang=="python" and expr.type=="list") or (self.lang in _ECMA and expr.type=="array"):
            items = parts(expr)[1:-1]
            _check(not items or len(items)%2==1 and all(c.type=="," for c in items[1::2]),_SHAPE)
            return items[::2]
        return None

    def record(self,stmt,action,identity,items=()):
        terms = self.values[identity]
        if len(self.history)>=_STATEMENTS or len(terms)+len(items)>_TERMS:
            raise Exhausted(_LIMIT)
        for value in items:
            self.scalar(value)
            terms.append((value,stmt))
        self.history.append((action,identity,len(items),stmt))

    def remember(self,call):
        # Store offsets, never a reference to the current contents of a slot.
        # Both logs are append-only, including after an alias is reassigned.
        identity = self.current(_receiver(call,self.lang))
        _check(identity is not None, _SHAPE)
        self.snapshots[call] = identity, len(self.values[identity]), len(self.history)
        return identity

    def allocate(self,stmt,seed=()):
        if len(self.values)>=_OBJECTS:
            raise Exhausted(_LIMIT)
        identity=len(self.values)
        self.values.append([])
        self.record(stmt,"create",identity,seed)
        return identity

    def write(self,stmt,name,value,hint,declared):
        slot = self.slot(name)
        _check(declared == (slot not in self.slots) and (not declared or slot==name)
               and slot not in self.fixed,_SHAPE)
        seed = self.create(value)
        if seed is not None:
            identity=self.allocate(stmt,seed)
        elif value.type=="identifier" and self.current(value) is not None:
            _check(self.lang!="go", _SHAPE)
            identity=self.current(value)
            self.record(stmt,"alias",identity)
        else:
            inner = value
            while inner.type=="parenthesized_expression":
                inner = _one(inner)
            if inner.type in _CALL:
                previous = self.remember(inner)
                self.record(stmt,"snapshot",previous)
            else:
                self.scalar(value)
            identity=None
        if not declared:
            _check((self.slots[slot] is None)==(identity is None),_SHAPE)
        if hint:
            token = hint.text.lstrip(b":").strip()
            if self.lang=="java":
                allowed = (b"StringBuilder",b"java.lang.StringBuilder") if identity is not None else (
                           b"String",b"java.lang.String")
                _check(token in allowed,_SHAPE)
            elif self.lang in _TS:
                _check(token==(b"string[]" if identity is not None else b"string"),_SHAPE)
            else:
                raise Unsupported(_SHAPE)
        self.slots[slot]=identity
        if ((self.lang in _ECMA and parts(stmt)[0].type=="const") or
                (self.lang=="java" and parts(stmt)[0].type=="modifiers")):
            self.fixed.add(slot)

    def statement(self,stmt):
        self.q.spend(1+stmt.descendant_count)
        if self.lang=="go" and stmt.type=="var_declaration":
            spec=_one(stmt)
            name=spec.child_by_field_name("name")
            _check(name in self.q.go_builders and self.slot(name)==name and name not in self.slots, _SHAPE)
            self.slots[name]=self.allocate(stmt)
            return
        if stmt.type=="expression_statement":
            expr=_one(stmt)
            if expr.type in _CALL:
                if getattr(self.q,"local_writers",False):
                    from .accumulator_writes import apply, writer_call
                    if writer_call(self.q,self.unit,expr):
                        apply(self,stmt,expr)
                        return
                obj,key,args=_member(expr,self.lang)
                identity=self.current(obj)
                method = b"push" if self.lang in _ECMA else b"WriteString" if self.lang=="go" else b"append"
                _check(identity is not None and key==method and len(args)==1,_SHAPE)
                self.record(stmt,"append",identity,args)
                return
            if expr.type=="assignment_expression":
                seq=parts(expr)
                _check(len(seq)==3 and seq[1].type=="=",_SHAPE)
                self.write(stmt,seq[0],seq[2],None,False)
                return
        name,value,hint=_declaration(stmt,self.lang)
        declared = self.lang!="python" or name==self.slot(name)
        self.write(stmt,name,value,hint,declared)

    def read(self,call,row,focus):
        # Advance once per local scope. An older read reached while visiting
        # a saved operand has already been observed by write().
        if call not in self.snapshots:
            while self.cursor < len(self.rows) and self.rows[self.cursor]!=focus:
                if self.cursor >= _STATEMENTS:
                    raise Exhausted(_LIMIT)
                stmt = self.rows[self.cursor]
                _check(stmt.end_byte <= focus.start_byte, _SHAPE)
                self.statement(stmt)
                self.cursor += 1
            _check(self.cursor < len(self.rows), _SHAPE)
            self.remember(call)
        identity,width,end = self.snapshots[call]
        row.update(identity=identity,storageEvents=[
            dict(action=op,identity=obj,count=count,site=_at(self.q.file,stmt))
            for op,obj,count,stmt in self.history[:end]])
        if getattr(self.q,"local_writers",False):
            from .accumulator_writes import attach
            attach(self,row,end)
        return "text-join",self.values[identity][:width],None


def components(query, call, row):
    try:
        focus = _focus(query.unit,call,linked=bool(query.text_links))
        if query.accumulator_state is None:
            _check(not query.unit.bindings.issues,_SHAPE)
            query.accumulator_state = _Prefix(query)
        prefix = query.accumulator_state
        prefix.q = query
        try:
            return prefix.read(call,row,focus)
        finally:
            # Keep the query and its syntax trees out of a reference cycle.
            prefix.q = None
    except UnmodeledCondition:
        raise Unsupported(_SHAPE) from None


def verify(row, edges, path, *, go=False, writers=False, linked_nodes=None):
    """Check the chronological allocation trace against every contributor."""
    from .review_inputs import _site, _member
    linked = linked_nodes is not None
    events = row.get("storageEvents")
    target = row.get("identity")
    if (type(events) is not list or not 1 <= len(events) <= _STATEMENTS or type(target) is not int
            or not 0 <= target < _OBJECTS or len(edges)>_TERMS):
        return False
    if writers!=("storageTag" in row):
        return False
    previous = previous_path = None
    next_id = end = 0
    shape = []
    for event in events:
        if type(event) is not dict:
            return False
        via = writers and event.get("action")=="writer"
        keys = {"action","identity","count","site"}
        if via:
            keys.add("path")
            if linked:
                keys.add("termOwners")
        if event.keys()!=keys:
            return False
        op, obj, n, site = (event[k] for k in ("action","identity","count","site"))
        if (not _site(site) or site["file"] != path
                or site["byteOffset"]["start"] < end and not (via and previous==site)
                or type(n) is not int or not 0 <= n <= _TERMS or type(obj) is not int):
            return False
        if go and (op == "alias" or op == "create" and n):
            return False
        prior_path = previous_path if previous==site else None
        previous = site if via else None
        if via:
            chain = event["path"]
            if (go or not 0<=obj<next_id or not n or type(chain) is not list or not 1<=len(chain)<=6):
                return False
            visited = []
            for step in chain:
                if (type(step) is not dict or step.keys()!={"target","operation"}
                        or not _site(step["target"]) or not linked and step["target"]["file"]!=path
                        or step["target"] in visited or not _member(step["target"],step["operation"])):
                    return False
                visited.append(step["target"])
            if prior_path and not _ordered(prior_path,chain):
                return False
            previous_path = chain
            if linked:
                owners = event["termOwners"]
                if (type(owners) is not list or len(owners)!=n
                        or any(type(k) is not int or not 0<=k<=len(chain) for k in owners)):
                    return False
                if obj==target and not _contributors(linked_nodes,edges[len(shape):len(shape)+n],owners,site,visited):
                    return False
        elif op == "create":
            if obj!=next_id or next_id>=_OBJECTS:
                return False
            next_id += 1
        elif (not 0 <= obj < next_id or op not in ("alias","append","snapshot") or n!=int(op=="append")):
            return False
        end = site["byteOffset"]["end"]
        if obj==target:
            shape.extend([site]*n)
    if writers:
        from .shape_schema import digest
        if row.get("storageTag")!=digest([target,row["site"],events]):
            return False
    return (target<next_id and end<=row["site"]["byteOffset"]["start"] and len(edges)==len(shape)
            and all(type(e) is dict and e.get("definition")==loc for e,loc in zip(edges,shape)))


def _ordered(first,second):
    """Compare consecutive appends from one invocation at the first diverging call."""
    for a,b in zip(first,second):
        if a["target"]!=b["target"]:
            return False
        x,y = a["operation"],b["operation"]
        if x!=y:
            return x["byteOffset"]["end"]<=y["byteOffset"]["start"]
    return False


def _contributors(nodes,edges,owners,site,targets):
    from .review_inputs import _member
    if len(edges)!=len(owners):
        return False
    for edge,owner in zip(edges,owners):
        index = edge.get("to") if type(edge) is dict else None
        if type(index) is not int or not 0<=index<len(nodes):
            return False
        child = nodes[index]
        if type(child) is not dict or "frame" in child:
            return False
        if owner and (child.get("kind")!="literal" or child.get("literalKind")!="string"):
            return False
        if not _member(targets[owner-1] if owner else site,child.get("site")):
            return False
    return True
