"""Ordered, bounded text operations supplied by the caller of an acceptance query."""
from typing import NamedTuple
from unicodedata import normalize, unidata_version

from .decision_errors import Exhausted

_NOTE = "explicit text operations before recognition, not inferred runtime substitutions"
_FORMS = ("NFC", "NFD", "NFKC", "NFKD")
_DECODERS = ("percent-component", "percent-form")
_SCOPES = ("all", "first", "last", "prefix", "suffix")
_TESTS = ("allow", "deny", "pattern", "counted", "hierarchy")
_MAX = 4096


class _Recipe(NamedTuple):
    steps: tuple
    test: object
    weight: int


def _literal(s):
    return type(s) is str and len(s) <= 16 and all(not 0xd800 <= ord(ch) <= 0xdfff for ch in s)


def bind(spec, recognizers):
    from .contracts import _require, _shape
    from .text_acceptance import _compile
    _shape(spec, "kind", "steps", "test")
    steps, condition = spec["steps"], spec["test"]
    _require(type(steps) is list and 1 <= len(steps) <= 4, "expected one to four text operations")
    _require(type(condition) is dict and type(condition.get("kind")) is str
             and condition["kind"] in _TESTS, "expected a terminal acceptance condition")
    plan = []
    for step in steps:
        _require(type(step) is dict and type(step.get("op")) is str, "expected a text operation")
        if step["op"] == "percent-decode":
            _shape(step, "op", "mode")
            _require(step["mode"] in ("component", "form"), "expected component or form decoding")
            plan.append(("percent-" + step["mode"], "", ""))
        elif step["op"] == "normalize":
            _shape(step, "op", "form")
            form = step["form"]
            _require(type(form) is str and form in _FORMS, "expected a Unicode normalization form")
            plan.append((form, "", ""))
        else:
            _shape(step, "op", "old", "new", "scope")
            old, new, scope = step["old"], step["new"], step["scope"]
            _require(step["op"] == "replace" and _literal(old) and old and _literal(new)
                     and type(scope) is str and scope in _SCOPES, "expected bounded literal substitution")
            plan.append((scope, old, new))
    target, test, weight = _compile(condition, recognizers)
    # Do not share mutable step dictionaries even with the private recipe.
    saved = dict(kind="rewrite", steps=[s.copy() for s in steps], test=target)
    return saved, _Recipe(tuple(plan), test, weight), 0


def _replace(value, op, old, new):
    if op == "all":
        # Bound the output before allocating it. Count non-overlapping
        # occurrences just as the literal replacement does.
        if len(new) > len(old) and len(value) + value.count(old)*(len(new)-len(old)) > _MAX:
            raise Exhausted("text operation expansion limit exceeded")
        return value.replace(old,new)
    if op == "prefix":
        start = 0 if value.startswith(old) else -1
    elif op == "suffix":
        start = len(value)-len(old) if value.endswith(old) else -1
    else:
        start = value.find(old) if op == "first" else value.rfind(old)
    return value if start < 0 else value[:start] + new + value[start+len(old):]


def prepare(bound, result, remaining):
    """One shared work ledger for both recognizers and all distinct inputs."""
    summary = {}

    def spend(n):
        nonlocal remaining
        remaining -= n
        if remaining < 0:
            raise Exhausted("text operation work limit exceeded")

    def wrap(name, recipe):
        if not isinstance(recipe, _Recipe):
            return recipe
        ops = [op for op, _, _ in recipe.steps]
        summary[name] = dict(operations=ops, test=bound.options[name]["test"]["kind"])
        if any(op in _FORMS for op in ops):
            summary["unicode"] = unidata_version

        def recognize(value):
            for op, old, new in recipe.steps:
                n = 1 + len(value)
                if op in _DECODERS:
                    from .word_form import decode
                    spend(10*n)
                    value = decode(value, op == "percent-form")
                elif op in _FORMS:
                    # Reordering combining marks can require quadratic work.
                    spend(n*n)
                    value = normalize(op, value)
                else:
                    spend(n*(1+len(old)))
                    value = _replace(value, op, old, new)
                if len(value) > _MAX:
                    raise Exhausted("text operation expansion limit exceeded")
                spend(1 + len(value))
            spend((1+len(value))*recipe.weight)
            return recipe.test(value)

        return recognize

    result["rewrites"] = summary
    result["assumptions"].append(_NOTE)
    return wrap("actual",bound.actual), wrap("expected",bound.expected)


def valid(summary, kinds, assumptions):
    """Check the redacted recipe shape. No replacement content is published."""
    if type(summary) is not dict or _NOTE not in assumptions:
        return False
    required = set()
    for side,kind in zip(("actual","expected"), kinds, strict=True):
        if kind != "rewrite":
            continue
        required.add(side)
        part = summary.get(side)
        if type(part) is not dict or part.keys() != {"test","operations"} or part["test"] not in _TESTS:
            return False
        ops = part["operations"]
        if (type(ops) is not list or not 1 <= len(ops) <= 4 or
                any(type(op) is not str or op not in _FORMS + _SCOPES + _DECODERS for op in ops)):
            return False
        if any(op in _FORMS for op in ops):
            required.add("unicode")
    if "unicode" in required:
        v = summary.get("unicode")
        if type(v) is not str or len(v) > 16 or not v.isascii() or len(v.split(".")) != 3 or not all(
                n.isdigit() for n in v.split(".")):
            return False
    return summary.keys() == required
