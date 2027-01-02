"""Separate Boolean control inputs from text components before solving."""
from .decision_errors import Unsupported


NOTE = ("Boolean tests have two primitive values, separate from text inputs, "
        "unannotated control-only variables are assumed Boolean")


def require(ok):
    if not ok:
        raise Unsupported("inconsistent Boolean and text bindings")


def primitive(slot,lang):
    from .argument_language import _slot
    require(slot is not None and slot.parent is not None)
    parent = slot.parent
    hint = parent.child_by_field_name("type")
    if lang=="java":
        if parent.type=="variable_declarator":
            hint = parent.parent.child_by_field_name("type")
        require(not parent.child_by_field_name("dimensions"))
    if lang=="go" and parent.type=="expression_list":
        hint = parent.parent.child_by_field_name("type")
    if hint:
        token = hint.text.strip().lstrip(b":").strip()
        if token==(b"bool" if lang in ("go","python") else b"boolean"):
            return "boolean"
        if token==b"var" and lang=="java":
            return None
    _slot(slot,lang)
    return "text" if hint else None


def annotate(query,node,frame,k):
    if node.type!="identifier" or "primitive" in query.nodes[k]:
        return
    unit = frame.unit if frame is not None else query.unit
    decl = node if frame is None and node in query.formals else unit.bindings.declaration(node)
    role = primitive(decl,unit.lang)
    if role:
        query.nodes[k]["primitive"] = role


def computed(node,lang):
    """Recognize a decision used as a value. The guard parser checks operands."""
    from .predicates import parts
    if node.type in ("not_operator","unary_expression"):
        return len(parts(node))==2 and parts(node)[0].type in ("!","not")
    if node.type in ("boolean_operator","binary_expression","comparison_operator"):
        p = parts(node)
        return len(p)==3 and p[1].type in ("&&","||","and","or","==","!=","===","!==",
                                          "in","not in","is","is not",">=","<=",">","<")
    if node.type in ("method_invocation","call","call_expression"):
        from .accumulator_origins import candidate, _member
        from .word_conditions import _METHODS
        if candidate(node):
            name = _member(node,lang)[1]
            return name in _METHODS.get(lang,{}) or lang=="java" and name==b"isEmpty"
    return False


def classify(model,code,roots):
    """Every operand has one role across copies, call boundaries and joins."""
    roles = {}
    def set_role(k,role):
        # Two call sites may allocate separate nodes for the same declaration.
        # The open input is named by its source position across every tuple.
        identity = -model.inputs.positions[k] if k in model.inputs.positions else k
        require(roles.setdefault(k,role)==role and model.binding_roles.setdefault(identity,role)==role
                and model.nodes[k].get("primitive",role)==role)

    for k in roots:
        set_role(k,"text")
    for i,(k,_,_) in enumerate(model.guards):
        set_role(k,"boolean" if i in model.flag_tests else "text")
    flags = set()
    for k in reversed(code):
        require(k in roles)
        node = model.nodes[k]
        role = roles[k]
        if node["kind"]=="literal":
            if role=="text":
                require(node["literalKind"]=="string")
            else:
                require(node["literalKind"]=="boolean" and type(node.get("flagValue")) is bool)
        if node["kind"]=="predicate-value":
            require(role=="boolean" and k in model.predicates)
            flags.add(k)
            # The computation can test both domains. Each operand is
            # independently typed by its test in the same activation.
            continue
        if role=="boolean":
            require(node["kind"] in ("read","group","literal","parameter","incoming-parameter",
                                      "return-argument","call-return","alternatives"))
            flags.add(k)
        for child in code[k]:
            set_role(child,role)
    for k in flags:
        model.boolean_mask |= model.inputs.positions.get(k,0)
    return flags


def evaluate(model,selected,values,k,row):
    for key,refs in selected.items():
        if key in model.predicates:
            start,table = model.predicates[key]
            values[key] = table[(row>>start) & (len(table)-1)]
        elif not refs:
            if key not in values:
                values[key] = model.nodes[key].get("flagValue")
        else:
            require(len(refs)==1)
            values[key] = values[refs[0]]
        require(type(values[key]) is bool)
    return values[k]
