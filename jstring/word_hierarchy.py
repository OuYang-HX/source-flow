"""A lexical model of virtual hierarchical names. Never consult the host OS."""
from typing import NamedTuple

from .decision_errors import Exhausted, Unsupported

_ANCHORS = ("relative", "root", "volume", "volume-root", "double-root")
_NOTE = ("explicit lexical name anchors and unmatched parent counts only, "
         "no filesystem, links, permissions or runtime resolution")


class _Name(NamedTuple):
    anchor: str
    ascents: int
    clean: str


def reduce_name(value, style):
    """Fold segments; count unmatched parents even when the anchor clips them."""
    if len(value) > 4096:
        raise Exhausted("hierarchical name length limit exceeded")
    if "\x00" in value:
        raise Unsupported("expected ordinary name text")
    anchor, prefix = "relative", ""
    if style == "portable":
        value = value.replace("\\", "/")
        if value.startswith("//"):
            anchor, prefix = "double-root", "//"
        elif len(value) >= 2 and value[0].isascii() and value[0].isalpha() and value[1] == ":":
            prefix, value = value[:2], value[2:]
            anchor = "volume"
            if value.startswith("/"):
                prefix += "/"
                anchor = "volume-root"
    if anchor == "relative" and value.startswith("/"):
        anchor, prefix = "root", "/"
    stack, ascents = [], 0
    for item in value.split("/"):
        if not item or item == ".":
            continue
        if item != "..":
            stack.append(item)
        elif stack:
            stack.pop()
        else:
            ascents += 1
    if anchor in ("relative", "volume"):
        stack = [".."]*ascents + stack
        return _Name(anchor, ascents, prefix + ("/".join(stack) or "."))
    return _Name(anchor, ascents, prefix + "/".join(stack))


def _valid(spec):
    if type(spec) is not dict or spec.keys() != {"kind","style","anchors","maxAscents","form"}:
        return False
    anchors = spec["anchors"]
    style = spec["style"]
    available = _ANCHORS[:2] if style == "slash" else _ANCHORS
    return (type(spec["kind"]) is str and spec["kind"] == "hierarchy"
            and type(style) is str and style in ("slash","portable")
            and type(anchors) is list and 1 <= len(anchors) <= len(available)
            and all(type(a) is str and a in available for a in anchors)
            and len(set(anchors)) == len(anchors)
            and type(spec["maxAscents"]) is int and 0 <= spec["maxAscents"] <= 32
            and type(spec["form"]) is str and spec["form"] in ("any","clean"))


def bind(spec):
    from .contracts import _require
    _require(_valid(spec), "expected a bounded lexical hierarchy condition")
    anchors = tuple(spec["anchors"])
    limit, style, form = spec["maxAscents"], spec["style"], spec["form"]

    def accept(text):
        result = reduce_name(text, style)
        return (result.anchor in anchors and result.ascents <= limit
                and (form == "any" or result.clean == text))

    return dict(spec, anchors=list(anchors)), accept, 4


def describe(options, data):
    rules = {}
    for side in ("actual", "expected"):
        condition = options[side]
        if condition["kind"] == "rewrite":
            condition = condition["test"]
        if condition["kind"] == "hierarchy":
            rules[side] = dict(condition, anchors=condition["anchors"].copy())
    if rules:
        data["hierarchies"] = rules
        data["assumptions"].append(_NOTE)


def valid(data, sides):
    rules = data.get("hierarchies")
    return (_NOTE in data["assumptions"] and type(rules) is dict and rules.keys() == sides
            and all(_valid(condition) for condition in rules.values()))
