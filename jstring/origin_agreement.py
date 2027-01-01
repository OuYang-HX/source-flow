"""Compare expanded primitive origin expressions without evaluating target code."""
from .decision_errors import Exhausted, Unsupported
from .local_components import _LINKS, _NODES

_MODEL = "expressions"
_NOTE = ("same literal tokens and ordered primitive operators after copies and argument substitution, "
         "no evaluation, conversions, control or external provenance inferred")
_COPY = ("read", "incoming-parameter", "alternatives", "return-argument", "call-return", "group")
_BINARY = ("+", "-", "*", "/", "%", "<<", ">>", ">>>", "&", "|", "^", "&^", "//")


def _fold(rows, token):
    """Intern a term once per node. A join succeeds only if every child agrees."""
    if not 1 <= len(rows) <= _NODES:
        raise Exhausted("origin expression node limit exceeded")
    table, active, done = {}, set(), {}
    choices = links = 0

    def visit(i):
        nonlocal links, choices
        if i in done:
            return done[i]
        if i in active or not 0 <= i < len(rows):
            raise Unsupported("invalid origin graph")
        active.add(i)
        row = rows[i]
        kind = row["kind"]
        edges = row.get("edges", ())
        links += len(edges)
        if links > _LINKS:
            raise Exhausted("origin expression edge limit exceeded")
        children = tuple(visit(edge["to"]) for edge in edges)
        if kind == "literal" and not children:
            key = kind, row["literalKind"], token(i, row["site"])
            value = table.setdefault(key, len(table))
        elif kind == "text-join":
            value = None if None in children else table.setdefault(("text-join",children),len(table))
        elif kind in _COPY and children:
            if len(children)>1:
                if kind not in ("alternatives","read","incoming-parameter"):
                    raise Unsupported("unexpected origin alternatives")
                choices += 1
            value = children[0] if all(c == children[0] for c in children) else None
        elif kind in ("unary","binary","plus"):
            op = "+" if kind=="plus" else row.get("operator")
            unary = kind=="unary"
            if len(children)!=(1 if unary else 2) or op not in (("+","-","~","^","!") if unary else _BINARY):
                raise Unsupported("unknown origin operator")
            value = None if None in children else table.setdefault(("op",op,children),len(table))
        else:
            raise Unsupported("unresolved origin term")
        done[i] = value
        active.remove(i)
        return value

    result = visit(0)
    if len(done)!=len(rows):
        raise Unsupported("orphaned origin terms")
    return dict(model=_MODEL, comparison="divergent" if result is None else "uniform",
                classes=[done[i] for i in range(len(rows))], choices=choices)


def project(ev, fact):
    """Derive a separate answer. An incomplete projection does not change the structural graph."""
    info = dict(model=_MODEL,comparison="unknown",classes=[],choices=0)
    fact["agreement"] = info
    fact["assumptions"].append(_NOTE)
    if not fact["complete"]:
        return
    if fact["comparison"] in ("mixed","parameter-component"):
        info["comparison"] = "input"
        return
    if fact["comparison"]!="literal-only":
        return
    remaining = 65536

    def token(i,site):
        nonlocal remaining
        span = site["byteOffset"]
        lo,hi = span["start"],span["end"]
        remaining -= hi-lo
        if hi-lo>4096 or remaining<0:
            raise Exhausted("literal origin budget exceeded")
        path = site["file"]
        return ev.language_of(path), ev._data[path][lo:hi]

    try:
        fact["agreement"] = _fold(fact["nodes"],token)
    except (Unsupported,Exhausted) as exc:
        info.update(status=exc.reason.value, reason=str(exc))


def verify(fact):
    """Check the internal certificate after the ordinary graph and site validation."""
    info = fact.get("agreement")
    if type(info) is not dict or info.get("model")!=_MODEL or _NOTE not in fact["assumptions"]:
        return "unverified"
    if info.get("comparison")=="divergent":
        return "choice"
    if info.get("comparison")!="uniform":
        return "unknown"
    rows, classes = fact["nodes"],info.get("classes")
    if (type(classes) is not list or len(classes)!=len(rows) or type(info.get("choices")) is not int
            or not all(type(k) is int and 0<=k<len(rows) for k in classes)):
        return "unverified"
    positions = {}
    remaining = 65536

    def token(i,site):
        nonlocal remaining
        span = site["byteOffset"]
        width = span["end"] - span["start"]
        remaining -= width
        key = site["file"],span["start"],span["end"]
        if (width>4096 or remaining<0 or positions.setdefault(key,classes[i])!=classes[i]):
            raise Unsupported("inconsistent origin evidence")
        # Literal class equality was checked against source in project().
        # Numeric IDs have meaning within this one decision only.
        return classes[i], width

    try:
        return None if _fold(rows,token)==info else "unverified"
    except (Unsupported,Exhausted):
        return "unverified"
