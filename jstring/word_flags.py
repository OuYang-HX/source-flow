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


def classify(model,code,roots):
    """Every operand has one role across copies, call boundaries and joins."""
    roles = {}
    def set_role(k,role):
        require(roles.setdefault(k,role)==role and model.binding_roles.setdefault(k,role)==role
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
        if role=="boolean":
            require(node["kind"] in ("read","group","literal","parameter","incoming-parameter",
                                      "return-argument","alternatives"))
            flags.add(k)
        for child in code[k]:
            set_role(child,role)
    for k in flags:
        model.boolean_mask |= model.inputs.positions.get(k,0)
    return flags


def evaluate(model,selected,values,k):
    for key,refs in selected.items():
        if not refs:
            if key not in values:
                values[key] = model.nodes[key].get("flagValue")
        else:
            require(len(refs)==1)
            values[key] = values[refs[0]]
        require(type(values[key]) is bool)
    return values[k]
