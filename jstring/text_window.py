"""Recover original and retained lengths in the language's actual indexing unit."""
from dataclasses import dataclass
import re

from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved
from .event_order import _Unknown
from .name_checks import _ECMA
from .shape_schema import digest
from .window_syntax import Window, _UNITS, limit, need


_METHODS = {"java":("java-substring",), "python":("python-slice",), "go":("go-slice",),
            "rust":("rust-range",), "c":("byte-prefix",), "cpp":("cpp-substr",),
            "sql":("sqlite-substr",), **dict.fromkeys(_ECMA, ("js-slice", "js-substring"))}
_NOTES = [
    "plain scalar strings, standard string operations, nonnegative integer endpoints",
    "the supplied observation requires complete text or cuts only at scalar boundaries",
    "UTF-8 narrow native strings, no implicit transcoding, normalization or grapheme segmentation",
]


def bind(obj):
    from .contracts import _shape, _require
    if "dialect" in obj:
        _shape(obj, "expect", "dialect")
        _require(obj["dialect"] == "sqlite", "expected an explicit SQLite dialect")
    else:
        _shape(obj, "expect", "argument", *(["prefix"] if "prefix" in obj else []))
        _require(type(obj["argument"]) is int and 0 <= obj["argument"] < 8)
        _require("prefix" not in obj or type(obj["prefix"]) is str
                 and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}",obj["prefix"]), "invalid byte prefix marker")
    _require(obj["expect"] in ("complete", "whole-characters"), "expected a text retention requirement")
    return obj.copy()


def _notes(policy):
    if "prefix" in policy:
        return [*_NOTES, "the specified byte prefix marker keeps at most the requested byte count"]
    if "dialect" in policy:
        return [*_NOTES, "SQLite substr on text, a positive one-based start and optional nonnegative count"]
    return _NOTES[:]


def unknown(reason):
    return dict(kind="text-window", comparison="unknown", status="unsupported", complete=False,
                assumptions=[], reasons=[reason])


@dataclass(frozen=True)
class _Text:
    original: int
    size: int
    boundaries: frozenset
    cuts: frozenset


def _integer(n):
    need(type(n) is int and 0 <= n <= 32767, "unsupported text or index arithmetic")
    return n


def _leaf(widths, unit):
    maximum = {"unicode-scalars":1,"utf16-units":2,"utf8-bytes":4}[unit]
    need(type(widths) is list and len(widths) <= 4096)
    end, boundaries = 0, {0}
    for width in widths:
        need(type(width) is int and 1 <= width <= maximum)
        end += width
        boundaries.add(end)
    limit(end <= 8192)
    return _Text(end, end, frozenset(boundaries), frozenset())


def _cut(method, source, lower, upper, idx):
    size = source.size
    start = 0 if lower is None else _integer(lower)
    end = size if upper is None else _integer(upper)
    if method == "sqlite-substr":
        need(start > 0, "expected positive SQLite start")
        start = min(size, start - 1)
        end = min(size, start + end)
    elif method == "cpp-substr":
        need(lower is not None and start <= size, "string start out of range")
        end = min(size, start + end)
    elif method in ("python-slice","js-slice","js-substring","byte-prefix"):
        if method == "byte-prefix":
            need(lower is None and upper is not None)
        if method.startswith("js-"):
            need(lower is not None)
        start, end = min(start, size), min(end, size)
        if method == "js-substring":
            start, end = min(start, end), max(start, end)
        else:
            end = max(start, end)
    else:
        need(method != "java-substring" or lower is not None)
        need(start <= end <= size, "window outside the source string")
    split = start not in source.boundaries or end not in source.boundaries
    need(method != "rust-range" or not split, "Rust str endpoint inside a UTF-8 scalar")
    result = _Text(source.original, end-start,
                   frozenset(b-start for b in source.boundaries if start <= b <= end), source.cuts | {idx})
    return result, dict(method=method, inputLength=size, start=start, end=end,
                        resultLength=result.size, splitBoundary=split)


def replay(f, file, lang):
    from .review_inputs import _site
    policy, scope, site = bind(f["policy"]), f["scope"], f["site"]
    need(lang in _METHODS and (lang == "sql") == ("dialect" in policy)
         and (lang == "c") == ("prefix" in policy) and f["assumptions"] == _notes(policy))
    rows, root = f["nodes"], f["root"]
    need(type(rows) is list and 1 <= len(rows) <= 128 and type(root) is int and 0 <= root < len(rows))
    need(_site(scope) and scope["file"] == file)
    unit = _UNITS[lang]
    values, slices = [], {}

    def inside(at, region):
        return (_site(at) and at["file"] == file and at["line"] >= region["line"]
                and region["byteOffset"]["start"] <= at["byteOffset"]["start"]
                and at["byteOffset"]["end"] <= region["byteOffset"]["end"])

    def previous(i):
        need(type(i) is int and 0 <= i < len(values))
        return values[i]

    need(inside(site, scope) and inside(rows[root]["site"], site))
    refs = f["arguments"]
    need(type(refs) is list and 1 <= len(refs) <= 8 and all(type(k) is int and 0 <= k < len(rows) for k in refs))
    if lang == "sql":
        need(refs == [root] and rows[root]["site"] == site)
    else:
        need(policy["argument"] < len(refs) and refs[policy["argument"]] == root)
        end = site["byteOffset"]["start"]
        for k in refs:
            arg = rows[k]["site"]
            need(inside(arg, site) and end < arg["byteOffset"]["start"] and arg["byteOffset"]["end"] < site["byteOffset"]["end"])
            end = arg["byteOffset"]["end"]
    for idx, row in enumerate(rows):
        op, at = row["op"], row["site"]
        need(inside(at, scope))
        if inside(at, site):
            need(any(inside(at, rows[k]["site"]) for k in refs))
        else:
            need(at["byteOffset"]["end"] <= site["byteOffset"]["start"])
        if op == "number":
            out = _integer(row["value"])
        elif op == "text":
            out = _leaf(row["widths"], unit)
        elif op == "define":
            out = previous(row["value"])
            need(row["declared"] is None or row["declared"] == ("number" if type(out) is int else "text"))
            need(at["byteOffset"]["end"] <= rows[row["value"]]["site"]["byteOffset"]["start"])
        elif op == "read":
            out = previous(row["source"])
            definition = rows[row["source"]]
            need(definition["op"] == "define" and definition["site"]["byteOffset"]["end"] <= at["byteOffset"]["start"])
        elif op == "length":
            text = previous(row["value"])
            need(isinstance(text, _Text) and inside(rows[row["value"]]["site"], at))
            out = text.size
        elif op == "cut":
            text, method = previous(row["source"]), row["method"]
            need(isinstance(text, _Text) and method in _METHODS[lang])
            a, b = (previous(row[k]) if row[k] is not None else None for k in ("start","end"))
            need(all(inside(rows[row[k]]["site"], at) for k in ("source","start","end") if row[k] is not None))
            out, detail = _cut(method, text, a, b, idx)
            slices[idx] = dict(detail, site=at)
        else:
            need(op in ("add","sub","mul"))
            a, b = previous(row["left"]), previous(row["right"])
            need(inside(rows[row["left"]]["site"],at) and inside(rows[row["right"]]["site"],at))
            if op == "add" and isinstance(a, _Text) and isinstance(b, _Text):
                need(lang not in ("c","rust","sql"))
                limit(a.original + b.original <= 8192)
                out = _Text(a.original+b.original, a.size+b.size,
                            a.boundaries | {k+a.size for k in b.boundaries}, a.cuts | b.cuts)
            else:
                a, b = _integer(a), _integer(b)
                out = _integer({"add":a+b, "sub":a-b, "mul":a*b}[op])
        values.append(out)
    result = values[root]
    need(isinstance(result, _Text) and (lang != "sql" or rows[root]["op"] == "cut"))
    cuts = [slices[i] for i in sorted(result.cuts)]
    split = any(c["splitBoundary"] for c in cuts)
    lost = result.original - result.size
    violation = lost > 0 if policy["expect"] == "complete" else split
    return dict(comparison="present" if violation else "absent", originalLength=result.original,
                resultLength=result.size, omittedUnits=lost, splitBoundary=split, unit=unit, cuts=cuts)


def describe(flow, file, node, unit, *, contract):
    try:
        window = Window(flow, file, node, unit, contract)
        f = dict(kind="text-window", complete=True, status="solved", reasons=[], policy=contract,
                 assumptions=_notes(contract), site=_at(file, node), scope=window.scope,
                 root=window.root, nodes=window.nodes, arguments=window.arguments)
        f.update(replay(f, file, unit.lang))
        f["evidenceTag"] = digest(f)
        return f
    except (IndexLimit, Exhausted, RecursionError):
        return dict(unknown("text window limit exceeded"), status="exhausted")
    except (Unsupported, Unresolved, _Unknown, UnicodeError) as err:
        return unknown(str(err) or "unverified text window")


def verified(f, side, path):
    site = f["site"]
    need(site["line"] == side["line"] and site["byteOffset"] == side["byteOffset"]
         and f["evidenceTag"] == digest({k:v for k,v in f.items() if k != "evidenceTag"}))
    result = replay(f, path, side["language"])
    need(digest(result) == digest({k:f[k] for k in result}))
    return result


def check(f, side, path):
    if f.get("comparison") == "present":
        return "text-loss", None
    try:
        need(verified(f, side, path)["comparison"] == "absent")
        return None, f["policy"]
    except (AttributeError, IndexError, KeyError, TypeError, ValueError, RecursionError):
        return "unverified", None


def brief(f, info):
    info.update(conditional=True, expect=f["policy"]["expect"],
                **{k:f[k] for k in ("unit","comparison","originalLength","resultLength","omittedUnits","splitBoundary")},
                windows=[dict(line=cut["site"]["line"], method=cut["method"], start=cut["start"], end=cut["end"])
                         for cut in f["cuts"][:6]], omittedWindows=max(0, len(f["cuts"])-6))
