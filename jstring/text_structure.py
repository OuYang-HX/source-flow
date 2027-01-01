"""Deterministic observers on whole, finite text results. No host parsing or regex."""
from __future__ import annotations

from . import json_text, return_text, text_shape
from .decision_errors import Exhausted, Unsupported

_FIELDS = {
    "separator": ("token", "quote", "escape"),
    "leader": ("token",),
    "quote": ("quote", "escape"),
    "escape": ("escape",),
    "balance": ("open", "close", "quote", "escape"),
}
MODELS = (*_FIELDS, "dfa", *json_text.MODELS)


def valid(spec):
    if json_text.valid(spec):
        return True
    if type(spec) is dict and type(spec.get("model")) is str and spec["model"] == "dfa":
        from .text_automaton import valid as valid_table
        return valid_table(spec)
    if type(spec) is not dict or type(spec.get("model")) is not str or spec["model"] not in _FIELDS:
        return False
    fields = _FIELDS[spec["model"]]
    if spec.keys() != {"model", *fields}:
        return False
    controls = [spec[k] for k in fields if k != "token"]
    if not all(map(text_shape.symbol, controls)) or len(set(controls)) != len(controls):
        return False
    if "token" not in fields:
        return True
    token = spec["token"]
    return (type(token) is str and 1 <= len(token) <= 8 and all(map(text_shape.symbol, token))
            and all(ch not in token for ch in controls))


def test(text, spec):
    """Return the chosen observation, or decline an ambiguous lexical state."""
    model = spec["model"]
    if model in json_text.MODELS:
        return json_text.test(text,spec)
    if model == "dfa":
        from .text_automaton import predicate
        return predicate(spec)(text)
    if model == "leader":
        token = spec["token"]
        return not text.startswith(token) or text.startswith(token, len(token))
    if model == "escape":
        return (len(text) - len(text.rstrip(spec["escape"]))) % 2 == 1
    escape, quote = spec["escape"], spec["quote"]
    quoted = observed = False
    i = depth = 0
    while i < len(text):
        ch = text[i]
        if ch == escape:
            if i + 1 == len(text):
                raise Unsupported("unpaired final escape")
            i += 2
            continue
        if ch == quote:
            quoted = not quoted
        elif not quoted:
            if model == "separator":
                if text.startswith(spec["token"], i):
                    observed = True
                    i += len(spec["token"])
                    continue
            elif model == "balance":
                if ch == spec["open"]:
                    depth += 1
                    if depth > 32:
                        raise Exhausted("text grouping depth limit exceeded")
                elif ch == spec["close"]:
                    if depth:
                        depth -= 1
                    else:
                        observed = True
        i += 1
    if model == "quote":
        return quoted
    if quoted:
        raise Unsupported("unclosed quoted region")
    return observed or depth != 0


def observer(spec, values):
    if sum(map(len, values)) > 65536:
        raise Exhausted("text observation work limit exceeded")
    if spec["model"] == "dfa":
        from .text_automaton import predicate
        return predicate(spec)
    return lambda text: test(text, spec)


def unknown(reason):
    data = return_text.unknown(reason)
    data.pop("groups")
    return dict(data, kind="text-structure", matching=[], other=[])


def describe(flow, file, node, unit, *, contract, _plans=None, local_helpers=False, transforms=False):
    try:
        if contract.get("dialect")=="postgresql":
            if unit.lang!="sql" or local_helpers or transforms:
                raise Unsupported("expected plain PostgreSQL CASE")
            data,projection = json_text.sql_partition(flow,file,node,unit,_plans)
        else:
            data,projection = text_shape.partition(flow,file,node,unit,_plans,local_helpers,transforms,
                                                    common_literals=contract["model"] in json_text.MODELS)
    except Exhausted as exc:
        return dict(unknown(str(exc)),status="exhausted")
    except Unsupported as exc:
        return unknown(str(exc))
    if data["complete"]:
        try:
            # Always inspect the full set of arriving values. One unsupported
            # suffix must invalidate even an already observed separator.
            projection.project(data, observer(contract, projection.values))
        except Exhausted as exc:
            return dict(unknown(str(exc)), status="exhausted")
        except Unsupported as exc:
            return unknown(str(exc))
    data.pop("groups")
    data.update(kind="text-structure", syntax=dict(contract))
    data.setdefault("matching", [])
    data.setdefault("other", [])
    if contract["model"] in json_text.MODELS:
        data["assumptions"].append("UTF-8 JSON grammar and only the specified receiver interpretation")
    else:
        data["assumptions"].append("only the supplied literal grammar over complete Unicode text")
    return data
