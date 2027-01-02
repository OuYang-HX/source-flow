"""Resolve declared exception families and earlier catch coverage without running code."""
from .arguments import _at, _atom
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved
from .exception_routes import _Analysis, _JAVA, _PYTHON
from .model import children
from .predicates import parts
from .py_bindings import _Unknown
from .shape_schema import digest

_PROPERTIES = ("general-catch", "general-throws", "shadowed-catch", "overlapping-catch")
_NOTES = [
    "ordinary java.lang and Python built-in exception hierarchies, stable names in the supplied snapshot",
    "general means a root class, Exception, or a bare except",
    "earlier handlers are tested in source order for each recognized type",
    "coverage concerns handler selection, not whether an exception is raised or an action succeeds",
]


def bind(obj):
    from .contracts import _require, _shape
    _shape(obj, "property")
    _require(obj["property"] in _PROPERTIES, "expected a catch or throws observation")
    return obj.copy()


def unknown(reason):
    return dict(kind="exception-declaration", comparison="unknown", complete=False, status="unsupported",
                assumptions=[], reasons=[reason])


def _need(ok, why="expected a complete ordinary catch or throws declaration"):
    if not ok:
        raise Unsupported(why)


def _limit(ok):
    if not ok:
        raise Exhausted("exception declaration limit exceeded")


def _syntax(analysis, node):
    untyped = False
    if node.type == "throws":
        values = children(node)
    elif node.type == "catch_clause":
        param = next((c for c in children(node) if c.type == "catch_formal_parameter"), None)
        _need(param)
        group = next((c for c in children(param) if c.type == "catch_type"), None)
        _need(group)
        values = children(group)
    else:
        _need(node.type == "except_clause" and not any(c.type == "*" for c in parts(node)),
              "exception groups require a different dispatch model")
        expr = node.child_by_field_name("value")
        if expr is None:
            _need(all(c.type == "block" for c in children(node)))
            values, untyped = [], True
        else:
            if expr.type == "as_pattern":
                _need(len(children(expr)) == 2)
                expr = children(expr)[0]
            expr = _atom(expr)
            values = children(expr) if expr.type == "tuple" else [expr]
    _need(values or untyped)
    _limit(len(values) <= 8)
    return dict(site=_at(analysis.file, node), bare=untyped,
                types=[dict(name=analysis.exception_type(v), site=_at(analysis.file, v)) for v in values])


def _clauses(analysis, node, mode):
    if mode == "general-throws":
        _need(analysis.java and node.type == "throws" and node.parent == analysis.unit.node)
        return [], _syntax(analysis, node)
    _need(node.type == ("catch_clause" if analysis.java else "except_clause")
          and node.parent.type in ("try_statement", "try_with_resources_statement"))
    clauses = [c for c in children(node.parent) if c.type == node.type]
    _need(node in clauses)
    _limit(len(clauses) <= 32)
    return [_syntax(analysis, c) for c in clauses[:clauses.index(node)]], _syntax(analysis, node)


def _covers(name, group, parents):
    while name is not None:
        if name in group:
            return True
        name = parents[name]
    return False


def _inside(point, scope, file):
    from .review_inputs import _site
    _need(_site(point) and point["file"] == file and scope["line"] <= point["line"])
    left, right = scope["byteOffset"], point["byteOffset"]
    _need(left["start"] < right["start"] < right["end"] <= left["end"])


def _decode(row, file, lang, parents, mode):
    variants, bare = row["types"], row["bare"]
    _need(type(bare) is bool and type(variants) is list and len(variants) <= 8
          and ((bare and lang == "python" and not variants) or (not bare and variants)))
    names = set()
    end = row["site"]["byteOffset"]["start"]
    for item in variants:
        name, where = item["name"], item["site"]
        _inside(where, row["site"], file)
        _need(where["byteOffset"]["start"] > end and name in parents)
        end = where["byteOffset"]["end"]
        if lang == "java" and mode != "general-throws":
            _need(not _covers(name, names, parents)
                  and not any(_covers(old, {name}, parents) for old in names),
                  "related alternatives in Java multi-catch")
        names.add(name)
    accepted = {n for n in parents if bare or _covers(n, names, parents)}
    general = bare or bool(names.intersection({"Exception", "Throwable", "BaseException"}))
    return general, accepted


def replay(f, file, lang):
    from .review_inputs import _site
    mode = f["property"]
    _need(lang in ("java", "python") and mode in _PROPERTIES)
    parents = _JAVA if lang == "java" else _PYTHON
    earlier, selected, scope = f["prior"], f["selected"], f["scope"]
    _need(_site(scope) and scope["file"] == file and selected["site"] == f["site"])
    _need(type(earlier) is list and len(earlier) <= 31)
    if mode == "general-throws":
        _need(lang == "java" and not earlier)
    taken, preceding = set(), []
    end = scope["byteOffset"]["start"]
    for row in [*earlier, selected]:
        _inside(row["site"], scope, file)
        offset = row["site"]["byteOffset"]
        _need(offset["start"] >= end)
        end = offset["end"]
        general, matched = _decode(row, file, lang, parents, mode)
        if row is selected:
            break
        preceding.append(sorted(matched - taken))
        taken.update(matched)
    effective, overlap = matched - taken, matched & taken
    flagged = {"general-catch":general, "general-throws":general,
               "shadowed-catch":not effective, "overlapping-catch":bool(overlap)}[mode]
    return dict(general=general, comparison="present" if flagged else "absent",
                declared=sorted(matched), dispatched=preceding, remaining=sorted(effective),
                coveredEarlier=sorted(overlap), fullyCovered=not effective)


def describe(flow, file, node, unit, *, contract):
    try:
        _need(unit.lang in ("java", "python"))
        root = flow.ev.root_of(file)
        _need(root and not root.has_error)
        _limit(root.descendant_count <= 8192 and root.end_byte <= 262144 and unit.node.descendant_count <= 2048)
        if unit.lang == "java":
            _need(not unit.node.child_by_field_name("type_parameters")
                  and not unit.node.parent.parent.child_by_field_name("type_parameters"),
                  "possible type parameter shadowing")
            pending = [unit.node]
            while pending:
                item = pending.pop()
                _need(item.type not in ("class_declaration", "enum_declaration", "record_declaration",
                      "interface_declaration", "class_body"), "local type scope")
                pending.extend(children(item))
        analysis = _Analysis(flow, file, unit)
        prior, selected = _clauses(analysis, node, contract["property"])
        result = dict(kind="exception-declaration", status="solved", complete=True, reasons=[],
                      assumptions=_NOTES[:], site=selected["site"], scope=_at(file, unit.node),
                      prior=prior, selected=selected, **contract)
        result.update(replay(result, file, unit.lang))
        result["evidenceTag"] = digest(result)
        return result
    except (Exhausted, IndexLimit, RecursionError):
        return dict(unknown("exception declaration limit exceeded"), status="exhausted")
    except (_Unknown, Unresolved, Unsupported) as exc:
        return unknown(str(exc) or "unresolved exception declarations")


def check(f, side, path):
    if f.get("comparison") == "present":
        return "declaration-witness", None
    try:
        site = f["site"]
        _need(site["line"] == side["line"] and site["byteOffset"] == side["byteOffset"]
              and f["assumptions"] == _NOTES
              and f["evidenceTag"] == digest({k:v for k,v in f.items() if k != "evidenceTag"}))
        result = replay(f, path, side["language"])
        _need(result["comparison"] == "absent" and digest(result) == digest({k:f[k] for k in result}))
        return None, f["property"]
    except (KeyError, AttributeError, IndexError, TypeError, ValueError, RecursionError):
        return "unverified", None


def brief(f, info):
    info.update(conditional=True, comparison=f["comparison"], property=f["property"], general=f["general"],
                bare=f["selected"]["bare"], types=[r["name"] for r in f["selected"]["types"]],
                remainingCount=len(f["remaining"]), coveredEarlierCount=len(f["coveredEarlier"]),
                priorLines=[r["site"]["line"] for r in f["prior"]], fullyCovered=f["fullyCovered"])
