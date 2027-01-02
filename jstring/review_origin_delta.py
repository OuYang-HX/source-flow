"""Compare one closed text result per revision, keeping joint caller vectors."""
from .decision_errors import Exhausted, Unsupported
from .invocation_vectors import MAX_CASES, incoming, vectors
from .review_text import _unknown

_COPY = ("read", "group", "call-return", "return-argument", "alternatives")
_LIMIT = "origin text comparison limit exceeded"
_MANY = "expected the same text on every structural alternative"
_MAX_RESULT = 4096
_MAX_ACCUMULATED = 65536


def _literal(data, node):
    loc = node["site"]["byteOffset"]
    token = data[loc["start"]:loc["end"]]
    # The structural solver has already admitted this token as a string.
    # Require exact, unescaped UTF-8 contents for the extra comparison.
    if (node.get("literalKind") != "string" or len(token) < 2 or token[:1] not in (b'"', b"'")
            or token[:1] != token[-1:] or token[:1] in token[1:-1]
            or any(x in token for x in (b"\\", b"\r", b"\n", b"\0"))):
        raise Unsupported("expected an unescaped primitive text literal")
    return token[1:-1]


def _utf8(data):
    from .units_of_text import _CODING
    header = data[:4096].removeprefix(b"\xef\xbb\xbf").replace(b"\r\n",b"\n").replace(b"\r",b"\n")
    lines = header.split(b"\n",2)
    if len(lines) < 3 and len(data) > 4096:
        return False
    for line in lines[:2]:
        m = _CODING.match(line)
        if m and m[1].lower() not in (b"utf-8", b"utf8"):
            return False
    return True


class _Text:
    def __init__(self, owner, sources, rows, lang):
        self.owner = owner
        self.sources = sources
        self.rows = rows
        self.lang = lang
        self.verified = set()
        self.work = 8192
        self.left = _MAX_ACCUMULATED

    def spend(self, n=1):
        self.work -= n
        self.owner.work -= n
        if min(self.work, self.owner.work) < 0:
            raise Exhausted(_LIMIT)

    def charge(self, n):
        self.left -= n
        self.owner.left -= n
        if n > _MAX_RESULT or min(self.left, self.owner.left) < 0:
            raise Exhausted(_LIMIT)

    def forms(self, binding, roots):
        self.path = {}
        memo = {}

        def visit(i):
            self.spend()
            if i in memo:
                return memo[i]
            node = self.rows[i]
            kind, edges = node["kind"], node.get("edges", ())
            if kind == "literal":
                file = node["site"]["file"]
                data = self.sources[file]
                if self.lang == "python" and file not in self.verified:
                    if not _utf8(data):
                        raise Unsupported("unconfirmed Python source encoding")
                    self.verified.add(file)
                value = _literal(data, node)
                self.charge(len(value))
            elif kind == "incoming-parameter" and edges:
                edge = incoming(edges, binding)
                self.path[edge["invocation"]] = edge
                value = visit(edge["to"])
            elif kind == "text-join":
                pieces = [visit(e["to"]) for e in edges]
                self.charge(sum(map(len,pieces)))
                value = b"".join(pieces)
            elif kind == "plus" and len(edges) == 2:
                left, right = (visit(e["to"]) for e in edges)
                self.charge(len(left) + len(right))
                value = left + right
            elif kind in _COPY and edges:
                value = visit(edges[0]["to"])
                for edge in edges[1:]:
                    other = visit(edge["to"])
                    self.charge(len(other))
                    if other != value:
                        raise Unsupported(_MANY)
            else:
                raise Unsupported("unresolved text component")
            memo[i] = value
            return value

        return tuple(visit(root) for root in roots)

    def unique(self):
        answer = None
        count = 0
        for (value,) in vectors(self, (0,), "text projection"):
            if count and value != answer:
                raise Unsupported(_MANY)
            answer = value
            count += 1
        return answer, count


def make(mode,selected,contract):
    if selected==("argument_language",):
        from .word_delta import Alignment as Paths
        return Paths(mode,contract)
    return Alignment(mode,selected,contract)


class Alignment:
    def __init__(self, mode, selected, contract):
        if (mode != "paired" or selected != ("argument_sources",) or not contract
                or contract.get("returns") != "text" or contract.get("selection") != "argument"):
            raise ValueError("origin comparison requires paired arguments and text returns")
        self.work = 1 << 20
        self.left = 1 << 22

    def compare(self, a, b, errors, before, after):
        if a is None or b is None or errors or a.language != b.language:
            return _unknown("expected one complete pair in the same language")
        left, right = a.facts["argument_sources"], b.facts["argument_sources"]
        if any(not f.get("complete") or f.get("comparison") != "literal-only" for f in (left,right)):
            limited = any(f.get("status") == "exhausted" for f in (left,right))
            return _unknown("expected two closed origin graphs", "exhausted" if limited else "unsupported")
        try:
            if left.get("linkage")=="snapshot" and right.get("linkage")=="snapshot":
                from .text_targets import target_key
                if target_key(left)!=target_key(right):
                    raise Unsupported("changed observation target")
                from .text_routes import compare
                return compare(_Text(self,before,left["nodes"],a.language),
                               _Text(self,after,right["nodes"],b.language),left,right)
            old, n = _Text(self, before, left["nodes"], a.language).unique()
            new, m = _Text(self, after, right["nodes"], b.language).unique()
        except (Unsupported, Exhausted) as exc:
            return _unknown(str(exc), exc.reason.value)
        return dict(complete=True, status="solved", comparison="equal" if old==new else "changed",
                    beforeCases=n, afterCases=m)


def brief(delta):
    if type(delta) is dict and "alignment" in delta:
        from .text_routes import brief as linked
        return linked(delta)
    keys = ("comparison", "beforeCases", "afterCases")
    if (type(delta) is not dict or delta.keys() != {"complete", "status", *keys}
            or delta["complete"] is not True or delta["status"] != "solved"
            or delta["comparison"] not in ("equal", "changed")
            or any(type(delta[k]) is not int or not 1 <= delta[k] <= MAX_CASES for k in keys[1:])):
        return dict(comparison="unknown")
    return {k:delta[k] for k in keys}


def equal(item):
    """Require validated singleton or route comparisons for the selected graph."""
    from .review_inputs import _graph
    from .review_questions import _retain
    if (item.get("status") not in ("changed","unresolved")
            or brief(item.get("textDelta"))["comparison"] != "equal"):
        return False

    def check(fact, side, path):
        if (fact.get("scope") not in ("function-return-components", "snapshot-return-components")
                or fact.get("selection") != "argument" or fact.get("returns") != "text"
                or fact.get("comparison") != "literal-only"
                or any(k in fact for k in ("operators","effects","integerBounds"))):
            return "unverified", None
        issue = _graph(fact, path, side.get("byteOffset"), agreement=True)
        if issue is not None or any(n["kind"] not in (*_COPY, "plus", "literal", "incoming-parameter", "text-join")
                                    or n["kind"]=="literal" and n["literalKind"]!="string"
                                    for n in fact["nodes"]):
            return "unverified", None
        from .text_targets import target_key
        if "observer" in fact and fact["observer"]["language"]!=side.get("language"):
            return "unverified",None
        return None, (fact["scope"],fact.get("storage"),fact.get("resolution"),fact.get("callerIndex"),
                      fact.get("linkage"),target_key(fact))

    if _retain(item, "argument_sources", check) is not None:
        return False
    left,right = (item[side]["facts"]["argument_sources"] for side in ("before","after"))
    if left.get("linkage")=="snapshot":
        from .text_routes import matches
        return matches(item["textDelta"],left,right)
    return "alignment" not in item["textDelta"]
