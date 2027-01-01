"""Compare two explicitly supplied recognizers on the texts of a single observation."""
from __future__ import annotations

from typing import NamedTuple

from .decision_errors import Exhausted, Unsupported
from .structure import position
from .text_choices import _row_ids

_NOTE = "two supplied whole-text acceptance conditions, only arriving rows, no target engine inferred"
_COMMON = "bounded common double-quoted escapes in source, before receiver operations"
_CASE = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")
_DIRECTIONS = ("excess", "missing", "different")
_LIMIT = 4096
_WORK = 524288


class _Bound(NamedTuple):
    options: dict
    actual: object
    expected: object
    work: int


def _compile(spec, recognizers):
    from .contracts import _require, _shape
    _require(type(spec) is dict and type(spec.get("kind")) is str, "expected an acceptance condition")
    kind = spec["kind"]
    if kind == "form":
        from .word_form import bind
        return bind(spec)
    if kind == "hierarchy":
        from .word_hierarchy import bind
        return bind(spec)
    if kind == "rewrite":
        from .word_rewrites import bind
        return bind(spec, recognizers)
    if kind in ("pattern","counted"):
        _shape(spec, "kind", "pattern")
        text = spec["pattern"]
        _require(type(text) is str and len(text) <= 128, "expected a bounded word pattern")
        # Only immutable input keys and compiled predicates live in this
        # request-local map. Every use still passes through schema validation.
        key = kind, text
        if recognizers is not None and key in recognizers:
            return spec.copy(), *recognizers[key]
        try:
            if kind == "counted":
                from .counted_words import compile_counted
                recognize, cost = compile_counted(text)
            else:
                from .regular_words import compile_word
                recognize, cost = compile_word(text), 1+len(text)
        except ValueError:
            _require(False, "unsupported whole-word pattern")
        if recognizers is not None:
            if len(recognizers)>=8:
                recognizers.pop(next(iter(recognizers)))
            recognizers[key] = recognize, cost
        return spec.copy(), recognize, cost
    _shape(spec, "kind", "case", "words")
    words = spec["words"]
    _require(kind in ("allow", "deny") and type(spec["case"]) is str and spec["case"] in ("exact","ascii"),
             "expected allow or deny with exact or ASCII comparison")
    _require(type(words) is list and 1 <= len(words) <= 32 and
             all(type(w) is str and len(w) <= 128 and
                 not any(0xd800 <= ord(ch) <= 0xdfff for ch in w) for w in words),
             "expected one to 32 bounded Unicode words")
    fold = spec["case"] == "ascii"
    options = frozenset(w.translate(_CASE) if fold else w for w in words)

    def recognize(text):
        return ((text.translate(_CASE) if fold else text) in options) == (kind=="allow")

    return dict(spec, words=words.copy()), recognize, 1


def bind(obj, *, recognizers=None):
    from .contracts import _require, _shape
    extra = tuple(k for k in ("helpers", "transforms", "nulls", "literals") if k in obj)
    _shape(obj, "actual", "expected", "relation", *extra)
    _require(type(obj["relation"]) is str and obj["relation"] in _DIRECTIONS,
             "expected excess, missing or different")
    if "nulls" in obj:
        _require(len(extra)==1 and type(obj["nulls"]) is str and obj["nulls"] in ("absent","possible"),
                 "expected only a SQL NULL policy")
    for key, value in (("helpers","locals"), ("transforms","literal"), ("literals","common")):
        _require(key not in obj or type(obj[key]) is str and obj[key]==value, "invalid text option")
    if type(obj["actual"]) is dict and obj["actual"].get("kind")=="source-pattern":
        _shape(obj["actual"],"kind")
        _require(type(obj["expected"]) is dict and obj["expected"].get("kind") in ("pattern","counted"),
                 "source patterns need a whole-word reference pattern")
        b,_,_ = _compile(obj["expected"],recognizers)
        return _Bound(dict(obj,actual=dict(kind="source-pattern"),expected=b),None,None,0)
    a, actual, ac = _compile(obj["actual"], recognizers)
    b, expected, bc = _compile(obj["expected"], recognizers)
    return _Bound(dict(obj,actual=a,expected=b),actual,expected,ac+bc)


def unknown(reason):
    return dict(kind="text-acceptance", status="unsupported", comparison="unknown", complete=False,
                reasons=[reason], assumptions=[], evidence=[], actualRows=[], expectedRows=[], disputed=[])


def _sql(flow, file, node, unit, nulls, plans):
    from .sql_case_influence import _prepare
    axes, values, notes, names = _prepare(flow,file,node,unit,nulls,plans)
    size = axes[3].bit_length()
    if size > _LIMIT:
        raise Exhausted("too many acceptance rows")
    evidence = [dict(file=file,role="selected read",**position(node)), *notes]
    answer = dict(inputs=size, excluded=[], kind="text-acceptance", scope="sql-case", nulls=nulls,
                  inputOrder="columns", parameters=[position(p) for p in names], evidence=evidence,
                  assumptions=["searched CASE with independent Boolean columns ordered by first reference, "
                               "last varies fastest, first TRUE wins, NULL " + nulls])
    return answer, values


def _diff(a, b, direction):
    if direction == "excess":
        return a & ~b
    if direction == "missing":
        return b & ~a
    return a ^ b


def _accept(data, values, bound):
    opts = bound.options
    cost = sum(1+len(text) for text in values)
    if cost>65536 or cost*bound.work > _WORK:
        raise Exhausted("word recognition work limit exceeded")
    a,b = bound.actual,bound.expected
    if opts["actual"]["kind"] == "rewrite" or opts["expected"]["kind"] == "rewrite":
        from .word_rewrites import prepare
        a,b = prepare(bound,data,_WORK - cost*bound.work)
    joint_form = False
    if opts["actual"]["kind"] == "form" or opts["expected"]["kind"] == "form":
        from .word_form import describe as describe_form, parse
        describe_form(opts,data)
        if opts["actual"]["kind"] == opts["expected"]["kind"] == "form":
            joint_form, a, b = True, a.accept, b.accept
    actual = expected = reached = 0
    for text, mask in values.items():
        reached |= mask
        if joint_form:
            text = parse(text)
        if a(text):
            actual |= mask
        if b(text):
            expected |= mask
    diff = _diff(actual, expected, opts["relation"])
    data.update(complete=True,status="solved",reasons=[],relation=opts["relation"],
                actualKind=opts["actual"]["kind"], expectedKind=opts["expected"]["kind"],
                comparison="unreachable" if not reached else "present" if diff else "absent",
                actualRows=list(_row_ids(actual)), expectedRows=list(_row_ids(expected)),
                disputed=list(_row_ids(diff)))
    if any(opts[s].get("test",opts[s])["kind"] == "hierarchy" for s in ("actual","expected")):
        from .word_hierarchy import describe
        describe(opts, data)
    data["assumptions"].append(_NOTE)
    return data


def describe(flow,file,node,unit,*,contract,_plans=None):
    from .text_shape import partition
    opts = contract.options
    try:
        if unit.lang=="sql":
            if "nulls" not in opts:
                raise Unsupported("SQL acceptance needs an explicit NULL model")
            data, values = _sql(flow,file,node,unit,opts["nulls"],_plans)
        else:
            if "nulls" in opts:
                raise Unsupported("expected a SQL CASE expression")
            data, observation = partition(flow,file,node,unit,_plans,"helpers" in opts,"transforms" in opts,
                                          common_literals="literals" in opts)
            if not data["complete"]:
                return dict(unknown("incomplete text projection"), status=data["status"], reasons=data["reasons"])
            data.pop("groups")
            data.update(kind="text-acceptance", scope="composed-text", inputOrder="parameters")
            values = observation.values
            if "literals" in opts:
                data["literals"] = "common"
                data["assumptions"].append(_COMMON)
        if opts["actual"]["kind"]=="source-pattern":
            from . import pattern_rows
            return pattern_rows.describe(data,values,opts)
        return _accept(data,values,contract)
    except (Unsupported, Exhausted) as issue:
        return dict(unknown(str(issue)), status=issue.reason.value)


def check(f, side, path):
    from .review_inputs import _site
    from .review_observations import _point
    from .review_queue import _rows

    bad = "unverified", None
    if f.get("comparison") != "absent":
        return ("match" if f.get("comparison")=="present" else "unknown"), None
    params, size = f.get("parameters"), f.get("inputs")
    scope, direction = f.get("scope"), f.get("relation")
    kinds = (f.get("actualKind"), f.get("expectedKind"))
    proof = f.get("evidence")
    patterns = kinds[0]=="source-pattern"
    if (direction not in _DIRECTIONS
            or not patterns and (_NOTE not in f["assumptions"]
                or any(k not in ("allow","deny","pattern","counted","rewrite","hierarchy","form") for k in kinds))
            or type(params) is not list or len(params)>16 or type(size) is not int or not 1 <= size <= _LIMIT
            or not all(_point(p,path) for p in params)
            or type(proof) is not list or not 1 <= len(proof) <= 256
            or not all(_site(p) and p["file"]==path for p in proof)
            or [p["byteOffset"] for p in proof if p.get("role")=="selected read"] != [side.get("byteOffset")]):
        return bad
    if scope == "sql-case":
        if (side["language"]!="sql" or f.get("inputOrder")!="columns" or not params
                or f.get("nulls") not in ("possible","absent") or f.get("excluded")!=[]
                or size!=(3 if f["nulls"]=="possible" else 2)**len(params)):
            return bad
    elif (scope!="composed-text" or side["language"]=="sql" or f.get("inputOrder")!="parameters"
          or "nulls" in f or len(params)>8 or size!=1<<len(params)):
        return bad
    if patterns:
        from . import pattern_rows
        return pattern_rows.check(f,size,_COMMON)
    if any(not _rows(f.get(k),size) for k in ("actualRows","expectedRows","excluded","disputed")):
        return bad
    a,b = set(f["actualRows"]), set(f["expectedRows"])
    if (len(f["excluded"])>=size or not (a|b).isdisjoint(f["excluded"]) or f["disputed"] or
            {"excess":a-b, "missing":b-a, "different":a^b}[direction]):
        return bad
    if "rewrite" in kinds:
        from .word_rewrites import valid
        if not valid(f.get("rewrites"),kinds,f["assumptions"]):
            return bad
    elif "rewrites" in f:
        return bad
    sides = {side for side,kind in zip(("actual","expected"), kinds)
             if kind == "hierarchy" or kind == "rewrite" and f["rewrites"][side]["test"] == "hierarchy"}
    model = (scope, f.get("nulls"), direction, kinds)
    if "literals" in f:
        if scope != "composed-text" or f["literals"] != "common" or _COMMON not in f["assumptions"]:
            return bad
        model += ("common-literals",)
    elif _COMMON in f["assumptions"]:
        return bad
    if "form" in kinds:
        from .word_form import valid as valid_form
        if not valid_form(f, {s for s,k in zip(("actual","expected"), kinds) if k=="form"}):
            return bad
        model += (f["forms"],)
    elif "forms" in f:
        return bad
    if "rewrites" in f:
        model += (f["rewrites"],)
    if sides:
        from .word_hierarchy import valid as valid_hierarchy
        if not valid_hierarchy(f, sides):
            return bad
        model += (f["hierarchies"],)
    elif "hierarchies" in f:
        return bad
    return None, model
