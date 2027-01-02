"""Bind explicit project assumptions to exact nodes of the current snapshot.

Requirements are data. They never name a file to open, supply a predicate to
execute or change an Inspector's ordinary, cached source facts.
"""
from __future__ import annotations

import json
import os

from .observation_names import OBSERVATIONS
from .decision_errors import (Exhausted, ExpectedIssue, InvalidInput, InvalidSource, Unsupported,
                              is_strict, legacy_failure, strict_decisions)
from .structure import enclosing, position

_LIMIT = 65536
_SAFE = 2 ** 53 - 1


def _require(test, reason="invalid contract"):
    if not test:
        raise (InvalidInput if is_strict() else ValueError)(reason)


def _pairs(items):
    result = dict(items)
    _require(len(result) == len(items), "duplicate contract key")
    return result


def _invalid_number(token):
    raise ValueError("expected finite integers in contract")


def parse(text: str) -> dict:
    """CLI-only decoding. Resolve paths in precisely the same way as --with-source."""
    _require(type(text) is str and len(text) <= _LIMIT and len(text.encode()) <= _LIMIT,
             "contract exceeds 64 KiB")
    try:
        data = json.loads(text, object_pairs_hook=_pairs, parse_constant=_invalid_number,
                          parse_float=_invalid_number)
    except (json.JSONDecodeError, RecursionError):
        raise ValueError("invalid contract JSON") from None
    _require(type(data) is dict, "expected a JSON contract object")
    for name in ("blocked", "rows", "calls", "providers", "parents"):
        if type(data.get(name)) is list:
            for entry in data[name]:
                if type(entry) is dict and type(entry.get("file")) is str:
                    _file(entry["file"])
                    entry["file"] = os.path.abspath(entry["file"])
    for name in ("target", "peer", "entry"):
        target = data.get(name)
        if type(target) is dict and type(target.get("file")) is str:
            target["file"] = os.path.abspath(_file(target["file"]))
    return data


def _shape(obj, *keys):
    _require(type(obj) is dict and len(obj) == len(keys) and obj.keys() == set(keys),
             "expected contract fields " + ", ".join(keys))


def _component_return_mode(obj):
    mode = obj["returns"]
    _require(type(mode) is str and mode in ("expressions", "locals", "text")
             and (mode == "expressions" or "effects" not in obj)
             and (mode != "text" or "selection" in obj and "operators" not in obj),
             "expected expression, local or text return components with compatible options")


def _file(file):
    _require(type(file) is str and 0 < len(file) <= 1024 and "\0" not in file,
             "invalid declaration file")
    return file


def _int(value, low=0, high=_SAFE):
    _require(type(value) is int and low <= value <= high, "integer outside contract bounds")
    return value


def _flag(value):
    _require(type(value) is bool, "expected a boolean in contract")
    return value


def _array(value, limit):
    _require(type(value) is list and len(value) <= limit, "invalid or excessive contract list")
    return value


def _predicate(obj, name):
    if "accepted" not in obj:
        _shape(obj, name)
        return None
    _shape(obj, name, "accepted")
    bits = obj["accepted"]
    _require(type(bits) is str and 1 <= len(bits) <= 256 and set(bits) <= {"0", "1"},
             "expected one to 256 ordered acceptance bits")
    return bits


def _maximum(obj):
    _shape(obj, "maximum")
    limit = obj["maximum"]
    if type(limit) is str:
        _require(0 < len(limit) <= 78 and limit.isascii() and limit.isdigit()
                 and (len(limit) == 1 or limit[0] != "0"), "expected unsigned decimal maximum")
        return int(limit)
    return _int(limit, high=10 ** 78 - 1)


def _span(ev, file, row):
    start = _int(row["start"])
    end = _int(row["end"], low=start + 1)
    return ev.exact_node(file, start, end)


def _class_bindings(ev, value, files):
    links = []
    for anchor in _array(value, 4):
        _shape(anchor, "file", "start", "end")
        source = _file(anchor["file"])
        _require(source not in files, "expected distinct external Java source files")
        files.add(source)
        name = _span(ev, source, anchor)
        if is_strict() and source in ev._errors and source not in ev._roots:
            issue = InvalidSource if source in ev._invalid_sources else Unsupported
            raise issue(ev.source_error(source))
        _require(ev.language_of(source) == "java" and name is not None and
                 name.type == "identifier" and name.parent is not None and
                 name.parent.type == "class_declaration" and
                 name.parent.child_by_field_name("name") == name,
                 "expected a supplied Java class name")
        links.append((source, name))
    return tuple(links)


def _anchor(ev, file, row):
    _shape(row, "start", "end")
    return _span(ev, file, row)


def _input_bounds(ev, file, rows):
    import re
    result = []
    for row in _array(rows, 16):
        _shape(row, "start", "end", "lower", "upper")
        for key in ("lower", "upper"):
            token = row[key]
            _require(type(token) is str and len(token) <= 20 and re.fullmatch(r"0|-?[1-9][0-9]*", token),
                     "expected a canonical decimal string")
        _require(int(row["lower"]) <= int(row["upper"]), "expected an ordered interval")
        result.append((_span(ev, file, row), row["lower"], row["upper"]))
    return tuple(result)


def _api(ev, obj):
    from .api_contracts import Declaration, Platform, Prohibition

    def ref(row):
        file = _file(row["file"])
        return Declaration(file, _span(ev, file, row))

    if "blocked" in obj:
        _shape(obj, "blocked", "complete")
        blocked = []
        for row in _array(obj["blocked"], 64):
            _shape(row, "file", "start", "end")
            blocked.append(ref(row))
        return Prohibition(tuple(blocked), _flag(obj["complete"]))
    _shape(obj, "targets", "rows", "complete")
    targets = tuple(_int(v) for v in _array(obj["targets"], 32))
    rows = []
    for row in _array(obj["rows"], 256):
        _shape(row, "file", "start", "end", "version", "present")
        rows.append((ref(row), _int(row["version"]), _flag(row["present"])))
    return Platform(targets, tuple(rows), _flag(obj["complete"]))


def _text_model(choice):
    _require(type(choice) is str and choice in {"boolean-text", "composed-text"},
             "expected Boolean choices of text")
    if choice == "composed-text":
        from . import return_text as model
    else:
        from . import text_choices as model
    return model


def _bind(ev, file, node, fact, obj, *, recognizers=None):
    _require(type(obj) is dict and type(fact) is str, "expected one fact and a contract object")
    if fact=="input_influence" and obj.get("model")=="integers":
        from .integer_influence import bind, describe
        return describe,bind(obj)
    if ("helpers" in obj or "transforms" in obj) and fact in (
            "input_influence", "text_shape", "text_structure", "argument_sources"):
        from functools import partial
        if "helpers" in obj:
            _require(type(obj["helpers"]) is str and obj["helpers"] == "locals", "expected helpers locals")
        if "transforms" in obj:
            _require(type(obj["transforms"]) is str and obj["transforms"] == "literal",
                     "expected literal text transformations")
        if fact == "argument_sources":
            _require(obj.get("choices") == "composed-text", "text options require composed text choices")
        if fact == "input_influence":
            _require(obj.get("model") in ("text", "length", "symbol", "structure"),
                     "text options require a text observation")
        describe, opts = _bind(ev, file, node, fact, {k: v for k, v in obj.items() if k not in ("helpers", "transforms")})
        return partial(describe, local_helpers="helpers" in obj, transforms="transforms" in obj), opts
    if fact == "text_acceptance":
        from .text_acceptance import describe, bind
        return describe, bind(obj,recognizers=recognizers)
    if fact == "text_structure":
        from .text_structure import describe, valid
        if type(obj.get("model")) is str and obj["model"] == "dfa":
            from .text_automaton import copy_spec
            try:
                return describe, copy_spec(obj)
            except ValueError:
                _require(False, "expected a complete bounded Unicode transition table")
        _require(valid(obj), "expected an unambiguous literal text grammar")
        return describe, dict(obj)
    if fact == "input_influence":
        from .input_influence import CASE_MODELS, MODELS, describe
        model, mask = obj.get("model"), obj.get("mask")
        _require(type(model) is str and model in MODELS, "expected a finite input observation")
        _require(type(mask) is int and 1 <= mask <= (65535 if model in ("boolean", "sql-boolean", *CASE_MODELS) else 255),
                 "expected a positive input bit mask")
        if model == "arguments":
            from .slot_influence import describe as observe
            _shape(obj, "model", "mask", "outputMask", *(("storage",) if "storage" in obj else ()))
            _require(type(obj["outputMask"]) is int and 1 <= obj["outputMask"] <= 255,
                     "expected a nonempty output mask")
            if "storage" in obj:
                _require(type(obj["storage"]) is str and obj["storage"] in ("indexed", "fields"),
                         "expected indexed or fields storage")
            return observe, dict(obj)
        if model in CASE_MODELS:
            _require(type(obj.get("nulls")) is str and obj["nulls"] in ("possible", "absent"),
                     "expected nulls possible or absent")
            if model != "sql-structure":
                _shape(obj, "model", "mask", "nulls")
                return describe, dict(obj)
        if model in ("structure", "sql-structure"):
            skip = ("model", "mask", "check", "nulls") if model == "sql-structure" else ("model", "mask", "check")
            spec = {k: v for k, v in obj.items() if k not in skip}
            spec["model"] = obj.get("check")
            _, checked = _bind(ev, file, node, "text_structure", spec)
            if checked["model"] == "dfa":
                return describe, dict(obj, transitions=checked["transitions"])
        elif model == "symbol":
            _shape(obj, "model", "mask", "region", "symbol", "minimum")
            _bind(ev, file, node, "text_shape", {k: obj[k] for k in ("region", "symbol", "minimum")})
        elif model == "sql-boolean":
            _shape(obj, "model", "mask", "nulls")
            _require(type(obj["nulls"]) is str and obj["nulls"] in ("possible", "absent"),
                     "expected nulls possible or absent")
        else:
            _shape(obj, "model", "mask")
        return describe, dict(obj)
    if fact == "object_paths":
        if obj.get("scope")=="arguments":
            from .java_observed_pairs import bind,describe
            return describe,bind(obj)
        if "scope" in obj:
            _shape(obj, "scope")
            _require(type(obj["scope"]) is str and obj["scope"] in ("members", "completion", "cycles", "iteration"),
                     "expected the members, completion, cycles or iteration scope")
            if obj["scope"] == "iteration":
                from .encounter_heap import describe
            elif obj["scope"] in ("completion","cycles"):
                from .completion_heap import describe
            else:
                from .member_heap import describe
            return describe, obj["scope"]
        if "dispatch" in obj:
            from .allocated_objects import describe
            combined = "storage" in obj
            _shape(obj, "dispatch", *(("storage",) if combined else ()))
            if combined:
                _require(type(obj["storage"]) is str and obj["storage"] == "indexed", "expected indexed storage")
            _require(type(obj["dispatch"]) is str and obj["dispatch"] == "allocated",
                     "expected exact allocation dispatch")
            return describe, "mixed" if combined else "allocated"
        from .indexed_objects import describe
        _shape(obj, "storage")
        _require(type(obj["storage"]) is str and obj["storage"] == "indexed", "expected indexed storage")
        return describe, "indexed"
    if fact == "text_shape":
        from .text_shape import REGIONS, describe, symbol
        _shape(obj, "region", "symbol", "minimum")
        _require(type(obj["region"]) is str and obj["region"] in REGIONS, "expected a text region")
        _require(symbol(obj["symbol"]), "expected a single Unicode scalar")
        _require(type(obj["minimum"]) is int and 1 <= obj["minimum"] <= 1024,
                 "expected a minimum from 1 to 1024")
        return describe, dict(obj)
    if fact == "argument_policy":
        if obj.get("model") == "integer-event":
            from .integer_event import bind
            return bind(obj)
        if obj.get("model")=="binary-error":
            from .binary_error import bind
            return bind(obj)
        if obj.get("model") == "finite-choices":
            from .finite_choices import bind
            return bind(obj)
        from .argument_policy import bind
        return bind(ev, file, node, obj)
    if fact == "argument_dependency":
        from .argument_dependency import describe
        from .call_contexts import _IDENTIFIER
        keys = ["entry", "inputMask", "outputMask"]
        if obj.get("selection") == "columns":
            from .sql_columns import describe
            _shape(obj, *keys, "selection")
            _require(type(obj["selection"]) is str and type(obj["entry"]) is str
                     and len(obj["entry"]) <= 63 and _IDENTIFIER.fullmatch(obj["entry"]),
                     "expected a simple SQL input relation name")
            _require(all(type(obj[k]) is int and 1 <= obj[k] <= 255 for k in ("inputMask", "outputMask")),
                     "expected nonempty SQL column masks")
            return describe, dict(obj)
        if "storage" in obj:
            _require(type(obj["storage"]) is str and obj["storage"] in ("indexed", "fields"),
                     "expected indexed or fields storage")
            keys.append("storage")
        if "inputs" in obj:
            _require(type(obj["inputs"]) is str and obj["inputs"] == "parameters-and-fields",
                     "expected parameters followed by Java class scalar fields")
            keys.append("inputs")
        if "writes" in obj:
            _require("storage" in obj and type(obj["writes"]) is str and obj["writes"] == "local",
                     "expected local helper writes with indexed or fields storage")
            keys.append("writes")
        if "selection" in obj:
            _require(type(obj["selection"]) is str and obj["selection"] == "return" and obj.get("outputMask") == 1,
                     "expected a single return expression as output")
            keys.append("selection")
        if "conditions" in obj:
            _require(type(obj["conditions"]) is str and obj["conditions"] in ("definitions", "observation", "outcomes"),
                     "expected definition, observation or outcome conditions")
            keys.append("conditions")
        if "entryFile" in obj:
            _file(obj["entryFile"])
            keys.append("entryFile")
        _shape(obj, *keys)
        _require(type(obj["entry"]) is str and _IDENTIFIER.fullmatch(obj["entry"]), "expected a simple entry name")
        _require(all(type(obj[k]) is int and 1 <= obj[k] <= 255 for k in ("inputMask", "outputMask")),
                 "expected two nonempty masks of up to eight positions")
        return describe, dict(obj)
    if fact == "argument_transfer":
        from .argument_transfer import bind, describe
        return describe, bind(obj)
    if fact == "argument_language":
        from .argument_language import bind, describe
        return describe, bind(obj)
    if fact == "argument_relation":
        from .argument_relation import AXES, FORM_MODELS, describe
        model = obj.get("model")
        _require(type(model) is str and (model in AXES or model in FORM_MODELS),
                 "expected index, window, storage, tail, linear or multiaffine")
        extra = ("unit", "extra") if model == "storage" else ("forms",) if model in FORM_MODELS else ()
        if model == "tail":
            extra = ("unit", "extra", "fixed", "countIndex")
        if "dialect" in obj:
            from .call_contexts import _IDENTIFIER
            from .sql_relation import describe
            extra += ("dialect","nulls","entry")
            _require(obj["dialect"]=="postgresql" and obj.get("nulls")=="excluded"
                     and type(obj.get("entry")) is str and len(obj["entry"])<=63
                     and _IDENTIFIER.fullmatch(obj["entry"]),
                     "expected PostgreSQL, non-null integer columns and an explicit input name")
        _shape(obj, "model", "minParameter", "maxParameter", *extra)
        _require(_int(obj["minParameter"], -32767, 32767) <= _int(obj["maxParameter"], -32767, 32767),
                 "expected ordered integer endpoints")
        if model in FORM_MODELS:
            from .inequalities import valid
            _require(valid(obj["forms"]), "expected a bounded integer matrix with a constant column")
            return describe, dict(obj, forms=[row.copy() for row in obj["forms"]])
        if model == "tail":
            from .direct_calls import _POSITIONAL_LIMIT
            fixed = _int(obj["fixed"], 1, _POSITIONAL_LIMIT)
            _int(obj["countIndex"], 0, fixed-1)
        if model in ("storage", "tail"):
            _int(obj["unit"], 1, 32767)
            _int(obj["extra"], 0, 32767)
        return describe, dict(obj)
    if fact == "return_region":
        from .return_region import _MODELS, describe
        _shape(obj, "model", "minParameter", "maxParameter")
        _require(type(obj["model"]) is str and obj["model"] in _MODELS, "expected automatic or element")
        _require(_int(obj["minParameter"], -32767, 32767) <= _int(obj["maxParameter"], -32767, 32767),
                 "expected ordered integer bounds")
        return describe, dict(obj)
    if fact == "loop_progress":
        from .loop_progress import MODELS, describe
        model = obj.get("model")
        _require(type(model) is str and model in MODELS, "expected a loop question")
        extra = ("maximum",) if model=="inputLimit" else ("operation",) if model=="operation" else ()
        bound,ceiling = 32767,65535
        if "summary" in obj:
            from .loop_intervals import MAX_INPUT, MAX_INT
            _require(type(obj["summary"]) is str and obj["summary"]=="ranges", "expected ranges")
            bound,ceiling = MAX_INPUT,MAX_INT
            extra += ("summary",)
        _shape(obj, "model", "minParameter", "maxParameter", *extra)
        _require(_int(obj["minParameter"], -bound, bound) <= _int(obj["maxParameter"], -bound, bound),
                 "expected ordered loop bounds")
        if model=="inputLimit":
            _int(obj["maximum"], 0, ceiling)
        if model=="operation":
            name = obj["operation"]
            _require(type(name) is str and 1<=len(name)<=128 and name.isascii() and name.isidentifier(),
                     "expected a simple operation name")
        return describe, dict(obj)
    if fact == "value_schema":
        from .value_schema import bind, describe
        return describe, bind(obj)
    if fact == "object_contract":
        if obj.get("model") == "write-keys":
            from .write_keys import bind, describe
            return describe,bind(obj)
        from .object_contract import bind, describe
        return describe,bind(obj)
    if fact == "class_hierarchy":
        from .class_hierarchy import METRICS, POLICIES, describe
        model = obj.get("model")
        if model in ("ancestry","privateFields","parentCall"):
            from .java_ancestry import describe, bind
            return describe, bind(obj)
        _require(type(model) is str and model in METRICS + POLICIES, "expected a class question")
        if model in METRICS:
            _shape(obj, "model", "maximum")
            _int(obj["maximum"], 0, 65535)
        else:
            _shape(obj, "model")
        return describe, dict(obj)
    if fact == "call_progress":
        from .call_progress import describe
        _shape(obj, "model")
        _require(type(obj["model"]) is str and obj["model"]=="boolean", "expected Boolean recursion")
        return describe, dict(obj)
    if fact == "event_requirement":
        from .event_requirement import bind, describe
        return describe, bind(obj)
    if fact == "monitor_scope":
        from .monitor_scope import MODELS, describe
        _shape(obj, "model")
        _require(type(obj["model"]) is str and obj["model"] in MODELS, "expected a monitor question")
        return describe, dict(obj)
    if fact == "member_policy":
        from .member_policy import MODELS, describe
        _shape(obj, "model")
        _require(type(obj["model"]) is str and obj["model"] in MODELS, "expected a declared member policy")
        return describe, dict(obj)
    if fact == "object_sharing":
        from .object_sharing import describe
        from .call_contexts import _IDENTIFIER
        by_arg = type(obj) is dict and obj.get("selection") == "argument"
        extras = ("branches",) if by_arg and "branches" in obj else ()
        if extras:
            _require(obj["branches"] in ("zero-tests","booleans"),"expected zero-tests or booleans")
        if type(obj) is dict and "helpers" in obj:
            _require(obj["helpers"] in ("locals", "snapshot"), "expected local or snapshot sharing helpers")
            extras += ("helpers",)
        if by_arg and "originArgument" in obj:
            _shape(obj, "originArgument", "selection", "argument", *extras)
            _int(obj["originArgument"], 0, 7)
            _int(obj["argument"], 0, 7)
            _require(obj["originArgument"] != obj["argument"], "expected two distinct argument indices")
            return describe, dict(obj)
        _shape(obj, "origin", "selection", *(("argument",) if by_arg else ()), *extras)
        _require(type(obj["origin"]) is str and _IDENTIFIER.fullmatch(obj["origin"])
                 and type(obj["selection"]) is str and obj["selection"] in ("argument", "return"),
                 "expected a named mutable local and selection")
        if by_arg:
            _int(obj["argument"], 0, 7)
        return describe, dict(obj)
    if fact == "handle_state":
        from .call_contexts import _IDENTIFIER
        from .handle_disposition import EXTRA, MODELS
        from .handle_protocol import describe
        model = obj.get("model") if type(obj) is dict else None
        if model=="keyed":
            from .keyed_protocol import bind,describe
            return describe,bind(obj)
        _require(type(model) is str and model in (*MODELS,"release-exit"), "expected a handle state model")
        if model=="release-exit":
            from .handle_exits import describe
            _require("classify" not in obj and obj.get("branches")=="zero-tests",
                     "expected zero-tests on handle exits")
        if model == "views":
            from .handle_views import bind
            return describe, bind(obj)
        if model == "typestate":
            from .handle_typestate import bind
            return describe, bind(obj)
        markers = ("acquire", "use", "release", *EXTRA.get(model, ()))
        optional = tuple(k for k in ("branches", "classify") if k in obj)
        if "classify" in obj:
            _require(type(obj["classify"]) is str and obj["classify"] == "markers",
                     "expected an explicit marker classification")
        if "branches" in obj:
            _require(type(obj["branches"]) is str and obj["branches"] == "zero-tests",
                     "expected zero-tests on numeric formals")
        if "exits" in obj:
            _require(model=="release-exit" and obj["exits"]=="explicit","expected explicit exits")
            optional += ("exits",)
        if model == "peak-cost":
            _shape(obj, "model", *markers, "maximum", *optional)
            _require(type(obj["maximum"]) is int and 0 <= obj["maximum"] <= 32 * 32767,
                     "expected an integer maximum from 0 to 1048544")
        else:
            _shape(obj, "model", *markers, *optional)
        names = [obj[key] for key in markers]
        _require(all(type(n) is str and _IDENTIFIER.fullmatch(n) for n in names)
                 and len(set(names)) == len(names), "expected distinct marker names")
        return describe, dict(obj)
    if fact == "call_contexts":
        from .call_contexts import _IDENTIFIER, describe
        model = obj.get("model")
        if model=="entry-declaration":
            from .entry_declaration import bind
            from .entry_use import describe
            return describe,bind(obj)
        if model=="entry-use":
            from .entry_use import bind,describe
            return describe,bind(obj)
        if model=="exception-escape":
            from .exception_calls import describe
            keys = ["model","branches"]
            if "entry" in obj:
                _require(type(obj["entry"]) is str and _IDENTIFIER.fullmatch(obj["entry"]),
                         "expected a simple exception boundary")
                keys.append("entry")
                if "receiver" in obj:
                    _require(type(obj["receiver"]) is str and obj["receiver"]=="exact","expected an exact receiver")
                    keys.append("receiver")
            _shape(obj,*keys)
            _require(obj["branches"]=="zero-tests","expected zero-tests on direct exception calls")
            return describe,dict(obj)
        if model in ("callback-overlap","callback-schedule","callback-interrupt"):
            from .callback_overlap import bind,describe
            return describe,bind(obj)
        if model in ("shared-callback", "callback-operation"):
            from .callback_bindings import describe
            keys = ("register",) if model == "shared-callback" else ("register", "operation")
            _shape(obj, "model", "branches", *keys)
            _require(all(type(obj[k]) is str and _IDENTIFIER.fullmatch(obj[k]) for k in keys)
                     and len({obj[k] for k in keys}) == len(keys) and obj["branches"] == "zero-tests",
                     "expected distinct callback roles and zero-tests")
            return describe, dict(obj)
        _require(type(model) is str and model in ("entry", "reentry", "shared-target"),
                 "expected entry, reentry or shared-target")
        keys = ["model"]
        if "receiver" in obj:
            _require(type(obj["receiver"]) is str and obj["receiver"]=="exact","expected an exact receiver")
            keys.append("receiver")
        for key in (("entry", "other") if model == "shared-target" else ("entry",)):
            _require(type(obj.get(key)) is str and _IDENTIFIER.fullmatch(obj[key]),
                     "expected a simple context entry name")
            keys.append(key)
            if key + "File" in obj:
                _file(obj[key + "File"])
                keys.append(key + "File")
        _shape(obj, *keys)
        return describe, dict(obj)
    if fact == "receiver_identity":
        from .receiver_identity import describe
        _shape(obj, "model")
        _require(type(obj["model"]) is str and obj["model"] == "cpp-this", "expected cpp-this")
        return describe, {}
    if fact == "routine_profile":
        from .routine_profile import GROUPS, describe
        _shape(obj, "group")
        _require(type(obj["group"]) is str and obj["group"] in GROUPS, "expected a statement observation group")
        return describe, dict(obj)
    if fact == "source_complexity":
        from .source_complexity import describe
        _shape(obj, "metric", "maximum")
        _require(type(obj["metric"]) is str and obj["metric"] in ("cyclomatic", "halstead-volume"),
                 "expected cyclomatic or halstead-volume")
        _require(type(obj["maximum"]) is int and 0 <= obj["maximum"] <= 65535,
                 "expected an integer maximum in 0..65535")
        return describe, dict(obj)
    if fact == "stable_constraints":
        from .stable_constraints import describe_composed
        _shape(obj, "copies")
        if type(obj["copies"]) is str and obj["copies"] == "piecewise":
            from .piecewise_copies import describe
            return describe, None
        _require(type(obj["copies"]) is str and obj["copies"] == "composed",
                 "expected composed copies")
        return describe_composed, None
    if fact == "sql_output_segments":
        from .postgres_bindings import describe
        _shape(obj, "dialect", "sources")
        _require(all(type(v) is str for v in obj.values())
                 and obj=={"dialect":"postgresql","sources":"bindings"},
                 "expected PostgreSQL structural bindings")
        return describe, dict(obj)
    if fact == "sql_logic":
        if "projection" in obj:
            from .sqlite_columns import describe
            _shape(obj, "dialect", "builtins", "projection")
            _require(all(type(v) is str for v in obj.values())
                     and obj == {"dialect": "sqlite", "builtins": "standard", "projection": "selected"},
                     "expected one selected SQLite result column with standard builtins")
            return describe, dict(obj)
        from .sqlite_scalar import describe
        _shape(obj, "dialect", "builtins")
        _require(all(type(v) is str for v in obj.values())
                 and obj == {"dialect": "sqlite", "builtins": "standard"},
                 "expected SQLite with standard builtins")
        return describe, dict(obj)
    if fact == "argument_sources":
        if "boundary" in obj:
            extra = ()
            if "linkage" in obj:
                _require(obj["linkage"]=="snapshot" and obj["boundary"]=="snapshot"
                         and obj.get("returns")=="text" and obj.get("selection")=="argument"
                         and not {"resolution","callerIndex","effects","operators"} & obj.keys()
                         and ("storage" not in obj or obj.get("writes") in ("local","snapshot")),
                         "expected linked text arguments, with an explicit writer scope for accumulators")
                extra = ("linkage",)
                if "receiver" in obj:
                    _require(obj["receiver"]=="qualified","expected a qualified observation")
                    extra += ("receiver",)
            if "selection" in obj:
                _require(type(obj["selection"]) is str and obj["selection"] == "argument",
                         "expected an entire positional argument")
                extra += ("selection",)
            if "storage" in obj:
                _require(type(obj["storage"]) is str and obj["storage"] == "accumulators"
                         and obj.get("returns") == "text", "expected accumulator storage with text returns")
                extra += ("storage",)
            if "writes" in obj:
                _require("storage" in obj and type(obj["writes"]) is str and (obj["writes"]=="local"
                         or obj["writes"]=="snapshot" and obj.get("linkage")=="snapshot"),
                         "expected local or explicitly linked accumulator writes")
                extra += ("writes",)
            if "agreement" in obj:
                _require(type(obj["agreement"]) is str and obj["agreement"] == "expressions"
                         and "selection" in obj and not {"effects","minParameter","choices"} & obj.keys(),
                         "expected expression agreement on a complete positional argument")
                extra += ("agreement",)
            if "operators" in obj:
                _require(type(obj["operators"]) is str and obj["operators"] == "eager",
                         "expected eager operators")
                extra += ("operators",)
            if "minParameter" in obj:
                _require("operators" in obj and "selection" in obj and obj.get("returns") == "locals",
                         "expected a complete eager argument with local returns")
                for low, high in (("minParameter", "maxParameter"), ("minAllowed", "maxAllowed")):
                    _require(_int(obj.get(low), -32767, 32767) <= _int(obj.get(high), -32767, 32767),
                             "expected an ordered inclusive integer interval")
                    extra += (low, high)
            if type(obj["boundary"]) is str and obj["boundary"] == "snapshot":
                from .snapshot_components import describe
                if "resolution" in obj:
                    _require(type(obj["resolution"]) is str and obj["resolution"] == "direct-names",
                             "expected direct names without aliases")
                    extra += ("resolution",)
                    if "callerIndex" in obj:
                        _require(type(obj["callerIndex"]) is str and obj["callerIndex"] == "by-name",
                                 "expected a by-name caller index")
                        extra += ("callerIndex",)
                    if "effects" in obj:
                        _require("selection" in obj and type(obj["effects"]) is str
                                 and obj["effects"] in ("scalar-writes", "scalar-aliases", "scalar-calls"),
                                 "expected a complete C++ argument for scalar writes")
                        extra += ("effects",)
                _shape(obj, "boundary", "returns", *extra)
                _component_return_mode(obj)
                return describe, None
            if "choices" in obj:
                _shape(obj, "boundary", "choices")
                describe = _text_model(obj["choices"]).describe
            elif "returns" in obj:
                from .component_returns import describe
                _shape(obj, "boundary", "returns", *extra)
                _component_return_mode(obj)
            else:
                from .local_components import describe
                _shape(obj, "boundary", *extra)
            _require(type(obj["boundary"]) is str and obj["boundary"] == "function",
                     "expected a function boundary")
            return describe, None
        from .argument_returns import describe
        _shape(obj, "returns")
        _require(type(obj["returns"]) is str and obj["returns"] == "parameters",
                 "expected parameter returns")
        return describe, None
    if fact in ("input_transfer", "transfer_graph"):
        if fact == "input_transfer":
            from .input_transfer import describe
        else:
            from .transfer_graph import describe
        _shape(obj, "entry")
        anchor = obj["entry"]
        _shape(anchor, "file", "start", "end")
        source = _file(anchor["file"])
        entry = _span(ev, source, anchor)
        if is_strict() and source not in ev._roots and source in ev._errors:
            issue = InvalidSource if source in ev._invalid_sources else Unsupported
            raise issue(ev.source_error(source))
        _require(entry is not None, "expected an exact entry parameter selection")
        return describe, (source, entry)
    if fact == "guarded_range":
        from .guarded_range import bind, describe
        return describe, bind(obj)
    if fact == "condition_state":
        from .condition_state import bind, describe
        return describe, bind(obj)
    if fact == "integer_contract":
        from .integer_contract import bind, describe
        return describe, bind(obj)
    if fact == "result_use":
        from .result_use import bind, describe
        return describe, bind(obj)
    if fact == "definition_use":
        from .definition_use import bind, describe
        return describe, bind(obj)
    if fact == "evaluation_gate":
        from .evaluation_gate import bind, describe
        return describe, bind(obj)
    if fact == "expression_reuse":
        from .expression_reuse import bind, describe
        return describe, bind(obj)
    if fact == "argument_uniqueness":
        from .argument_uniqueness import bind, describe
        return describe, bind(obj)
    if fact == "local_scope":
        from .local_scope import bind, describe
        return describe, bind(obj)
    if fact == "switch_dispatch":
        from .switch_dispatch import bind, describe
        return describe, bind(obj)
    if fact == "handler_response":
        from .handler_response import bind, describe
        return describe, bind(obj)
    if fact == "object_writes":
        from .object_writes import bind, describe
        return describe, bind(obj)
    if fact == "object_comparison":
        from .object_comparison import bind, describe
        return describe, bind(obj)
    if fact == "exception_declaration":
        from .exception_declaration import bind, describe
        return describe, bind(obj)
    if fact == "optional_value":
        from .optional_value import bind, describe
        return describe, bind(obj)
    if fact == "definite_assignment":
        from .definite_assignment import bind, describe
        return describe, bind(obj)
    if fact == "text_window":
        from .text_window import bind, describe
        return describe, bind(obj)
    if fact == "pointer_origin":
        from .pointer_origin import bind, describe
        return describe, bind(obj)
    if fact == "boolean_contract":
        from .boolean_contract import bind, describe
        return describe, bind(obj)
    if fact == "boolean_outcomes":
        from .boolean_outcomes import bind, describe
        return describe, bind(obj)
    if fact == "storage_values":
        from .storage_contract import bind, describe
        return describe, bind(obj)
    if fact == "copy_policy":
        from .copy_policy import CopyPolicy, CopyRequirement, _ALLOWED, describe
        _shape(obj, "members")

        def alternatives(entries):
            out = []
            for entry in _array(entries, len(_ALLOWED)):
                _shape(entry, "form", "status")
                pair = entry["form"], entry["status"]
                _require(all(type(word) is str and len(word) <= 16 for word in pair)
                         and pair in _ALLOWED and pair not in out, "invalid allowed copy declaration")
                out.append(pair)
            _require(out, "expected at least one allowed copy declaration")
            return tuple(out)

        rules = []
        for row in _array(obj["members"], 32):
            _shape(row, "start", "end", "constructor", "assignment")
            rules.append(CopyRequirement(_span(ev, file, row), alternatives(row["constructor"]),
                                         alternatives(row["assignment"])))
        _require(rules, "expected a pointer member")
        return describe, CopyPolicy(file, node, tuple(rules))
    if fact == "input_contexts":
        from .input_contexts import InputContextContract, describe
        _shape(obj, "calls", "inputs")
        chain, cases = [], []
        for row in _array(obj["calls"],4):
            _shape(row, "file", "start", "end")
            name = _file(row["file"])
            chain.append((name, _span(ev, name, row)))
        for vector in _array(obj["inputs"],32):
            cases.append(tuple(x if x is None or type(x) is bool else _int(x,-_SAFE,_SAFE)
                               for x in _array(vector,8)))
        _require(chain and cases, "expected calls and input tuples")
        return describe, InputContextContract(file, node, tuple(chain), tuple(cases))
    if fact == "argument_slots":
        from .argument_slots import SlotContract, describe
        _shape(obj, "target", "required", "minimum", "maximum")
        target = _anchor(ev, file, obj["target"])
        anchors = tuple(_anchor(ev, file, row) for row in _array(obj["required"], 32))
        lower = _int(obj["minimum"])
        upper = None if obj["maximum"] is None else _int(obj["maximum"], lower)
        return describe, SlotContract(file, node, target, anchors, lower, upper)
    if fact == "named_inputs":
        from .named_inputs import NamedInputContract, _name_ok, describe
        _shape(obj, "target", "parameter", "keys", "closed", "unique")
        target = _anchor(ev, file, obj["target"])
        parameter = _anchor(ev, file, obj["parameter"])
        keys = {}
        for item in _array(obj["keys"], 32):
            _shape(item, "name", "required")
            name = item["name"]
            _require(_name_ok(name) and name not in keys, "expected distinct bounded input keys")
            keys[name] = _flag(item["required"])
        return describe, NamedInputContract(file, node, target, parameter, tuple(keys.items()),
                                            _flag(obj["closed"]), _flag(obj["unique"]))
    if fact == "allocation_contexts":
        from .allocation_contexts import describe
        _shape(obj, "closedParentImports")
        _require(_flag(obj["closedParentImports"]), "expected a closed superclass import set")
        return describe, True
    if fact == "path_counts":
        from .path_counts import PathContract, describe
        return describe, PathContract(file, node, _maximum(obj))
    if fact == "identities":
        from .return_identities import describe
        _shape(obj, "returns")
        _require(type(obj["returns"]) is str and obj["returns"] == "parameters",
                 "expected parameter return semantics")
        return describe, "parameters"
    if fact == "finite_assertions":
        from .finite_assertions import describe
        if "integers" in obj:
            if "projection" in obj or "parents" in obj:
                _shape(obj, "members", "loops", "integers", "providers", "projection", "parents")
            elif "providers" in obj:
                _shape(obj, "members", "loops", "integers", "providers")
            else:
                _shape(obj, "members", "loops", "integers")
            _require(type(obj["integers"]) is str and obj["integers"] == "java32",
                     "expected java32 int semantics")
        else:
            _shape(obj, "members", "loops")
        members, loops = obj["members"], obj["loops"]
        if type(members) is str and members == "nonvirtual":
            _require(type(loops) is str and loops == "structured" and "integers" in obj
                     and "providers" not in obj, "nonvirtual requires structured java32 without providers")
            return describe, (True, True, "nonvirtual")
        _require(type(members) is str and members in ("private", "declared"),
                 "expected private or declared members")
        _require(type(loops) is str and loops in ("basic", "structured"),
                 "expected basic or structured loops")
        if "providers" in obj:
            _require(members == "declared", "providers require declared member semantics")
            files = {file}
            links = _class_bindings(ev, obj["providers"], files)
            _require(links, "expected one to four explicit Java providers")
            switches = True, loops == "structured", True, links
            if "parents" in obj:
                _require(type(obj["projection"]) is str and obj["projection"] == "constants",
                         "expected constants projection")
                return describe, (*switches, _class_bindings(ev, obj["parents"], files))
            return describe, switches
        if "integers" in obj:
            return describe, (members == "declared", loops == "structured", True)
        if members == "private" and loops == "basic":
            return None, None
        return describe, (members == "declared", loops == "structured")
    if fact == "sequence_boundary":
        from .sequence_boundary import bind, describe
        return describe, bind(obj)
    if fact == "sequence_state":
        from .sequence_state import describe
        if "width" in obj:
            _shape(obj, "require", "width", "rows", "equal")
            _require(type(obj["require"]) is str and obj["require"] == "row-layout",
                     "expected a row-layout requirement")
            width = _int(obj["width"], 1, 64)
            rows = _int(obj["rows"], 1, 64)
            columns = set()
            for pair in _array(obj["equal"], 32):
                _require(len(_array(pair, 2)) == 2, "expected two column indices")
                a, b = sorted(_int(i, high=width - 1) for i in pair)
                _require(a != b and (a, b) not in columns, "expected distinct column pairs")
                columns.add((a, b))
            return describe, ("row-layout", (width, rows, tuple(sorted(columns))))
        if "marker" in obj:
            _shape(obj, "marker", "require")
            mode = obj["require"]
            _require(type(mode) is str and mode in ("no-loss", "no-gain", "preserve"),
                     "expected an explicit marker count requirement")
            return describe, (mode, _int(obj["marker"], high=32767))
        _shape(obj, "require")
        _require(type(obj["require"]) is str and obj["require"] == "length-prefix",
                 "expected a length-prefix requirement")
        return describe, ("length-prefix", None)
    if fact == "loop_work":
        from .loop_work import describe, size_limit
        if "maxDegree" in obj:
            _shape(obj, "maxDegree")
            return describe, (None, _int(obj["maxDegree"], high=6))
        _shape(obj, "size", "maximum")
        size = _int(obj["size"], high=size_limit(ev.language_of(file)))
        return describe, (size, _maximum({"maximum": obj["maximum"]}))
    if fact == "invocations":
        return None, _maximum(obj)
    if fact == "call_totals":
        from .call_totals import describe
        _shape(obj, "sites", "maximum")
        rows = _array(obj["sites"], 16)
        _require(rows, "expected at least one call site")
        maximum = _maximum({"maximum": obj["maximum"]})
        sites = tuple(_anchor(ev, file, row) for row in rows)
        if is_strict() and any(site is None for site in sites):
            raise InvalidInput("expected exact call-site selections")
        _require(len({(row["start"], row["end"]) for row in rows}) == len(rows),
                 "expected distinct call sites")
        return describe, (sites, maximum)
    if fact == "extensions":
        _shape(obj, "required")
        _require(type(obj["required"]) is str and obj["required"] in ("sign", "zero"),
                 "expected sign or zero extension")
        return None, obj["required"]
    if fact == "event_order":
        from .event_order import OrderContract, describe
        _shape(obj, "predecessor")
        _shape(obj["predecessor"], "start", "end")
        return describe, OrderContract(file, node, _span(ev, file, obj["predecessor"]))
    if fact == "assertion_paths":
        from .assertion_paths import AssertionContract, describe
        _shape(obj, "inputs")
        inputs = tuple(tuple(_flag(n) for n in _array(row, 8))
                       for row in _array(obj["inputs"], 256))
        return describe, AssertionContract(file, node, inputs)
    if fact == "native_updates":
        from .native_updates import NativeUpdateContract, describe
        from .promotions import _MODELS
        _shape(obj, "model", "inputs")
        model = obj["model"]
        _require(type(model) is str and model in _MODELS, "unsupported integer width model")
        return describe, NativeUpdateContract(file, node, model, _input_bounds(ev, file, obj["inputs"]))
    if fact == "go_updates":
        from .go_updates import GoUpdateContract, describe
        _shape(obj, "inputs")
        return describe, GoUpdateContract(file, node, _input_bounds(ev, file, obj["inputs"]))
    if fact == "truth":
        from .java_truth import describe
        _shape(obj, "model")
        _require(type(obj["model"]) is str and obj["model"] == "java32", "expected java32 expression model")
        return describe, None
    if fact == "number_bits":
        from .number_bits import NumberBitsContract, describe
        if "scope" in obj:
            if "budget" in obj:
                from .number_bits import describe_subtree as describe
                _shape(obj, "required", "scope", "budget")
                _require(type(obj["budget"]) is str and obj["budget"] == "subtree",
                         "expected a subtree budget")
            else:
                _shape(obj, "required", "scope")
            _require(type(obj["scope"]) is str and obj["scope"] == "expression",
                     "expected expression scope")
        else:
            _shape(obj, "required")
        _require(type(obj["required"]) is str and obj["required"] == "mathematical-integer",
                 "expected a mathematical-integer requirement")
        return describe, NumberBitsContract(file, node, obj["required"], obj.get("scope"))
    if fact == "byte_order":
        from .byte_order import ByteOrderContract, describe
        numbers = "numberInputs" in obj
        _shape(obj, "channels", "required", *(("numberInputs",) if numbers else ()))
        if numbers:
            _require(_flag(obj["numberInputs"]) and ev.language_of(file) == "javascript",
                     "only JavaScript supports the explicit Number input assumption")
        order = obj["required"]
        _require(type(order) is str and order in ("little", "big"), "expected a byte order")
        channels = tuple(_anchor(ev, file, ch) for ch in _array(obj["channels"], 4))
        return describe, ByteOrderContract(file, node, channels, order, numbers)
    if fact == "field_mapping":
        from .field_mapping import FieldMappingContract, describe, validate_fields
        _shape(obj, "fields")
        fields = []
        for row in _array(obj["fields"], 8):
            _shape(row, "source", "target", "range")
            bounds = _array(row["range"], 2)
            _require(len(bounds)==2, "expected two endpoints per input field")
            fields.append((row["source"], row["target"], *bounds))
        roles = tuple(fields)
        validate_fields(roles)
        return describe, FieldMappingContract(file, node, roles)
    if fact == "type_partitions":
        from .type_partitions import TypePartitionContract, describe
        accepted = _predicate(obj, "axes")
        axes = []
        for axis in _array(obj["axes"], 4):
            row = _array(axis, 7)
            _require(all(type(tag) is str and 0 < len(tag) <= 16 for tag in row),
                     "expected primitive type names")
            axes.append(tuple(row))
        return describe, TypePartitionContract(file, node, tuple(axes), accepted)
    if fact == "sql_predicate" and "column" in obj:
        from .sql_key_ranges import KeyRange, describe, valid_name
        _shape(obj, "column", "minKey", "maxKey", "rowsPerKey", "maximumRows")
        _require(valid_name(obj["column"]), "expected one unquoted column name")
        lo = _int(obj["minKey"], -(2**31), 2**31-1)
        hi = _int(obj["maxKey"], lo, 2**31-1)
        weight = _int(obj["rowsPerKey"], 1)
        _require((hi-lo+1)*weight <= _SAFE, "row count exceeds exact output range")
        return describe, KeyRange(file, node, obj["column"].lower(), lo, hi, weight, _int(obj["maximumRows"]))
    if fact == "sql_predicate":
        from .sql_predicate import SqlPredicateContract, describe
        accepted = _predicate(obj, "columns")
        columns = []
        for row in _array(obj["columns"], 4):
            _shape(row, "start", "end", "values")
            axis = tuple(None if v is None else _int(v, -32767, 32767) for v in _array(row["values"], 256))
            columns.append((_span(ev, file, row), axis))
        return describe, SqlPredicateContract(file, node, tuple(columns), accepted)
    if fact in ("int_summaries", "finite_influence", "predicate_table"):
        from .int_summaries import IntSummaryContract, describe
        model = IntSummaryContract
        if fact == "finite_influence":
            from .finite_influence import describe
        elif fact == "predicate_table":
            from .predicate_table import PredicateContract, describe
            model = PredicateContract
        if fact == "predicate_table":
            accepted = _predicate(obj, "intervals")
        else:
            _shape(obj, "intervals")
        pairs = []
        for pair in _array(obj["intervals"], 4):
            _require(len(_array(pair, 2)) == 2, "expected a closed interval")
            pairs.append(tuple(_int(value, -(1 << 31), (1 << 31)-1) for value in pair))
        if fact == "predicate_table":
            return describe, model(file, node, tuple(pairs), accepted)
        return describe, model(file, node, tuple(pairs))
    if fact == "interleavings":
        from .interleavings import InterleavingContract, describe
        window = None
        if "windowStart" in obj:
            _shape(obj, "peer", "lanes", "initial", "windowStart")
            window = _int(obj["windowStart"], 0, 10)
        else:
            _shape(obj, "peer", "lanes", "initial")
        peer = obj["peer"]
        _shape(peer, "file", "start", "end")
        other = _file(peer["file"])
        lanes = _array(obj["lanes"], 2)
        _require(len(lanes) == 2, "expected two lanes")
        entries = []
        for source, lane in zip((file, other), lanes, strict=True):
            steps = []
            for row in _array(lane, 12):
                _shape(row, "start", "end", "action")
                steps.append((_span(ev, source, row), _int(row["action"], -4, 4)))
            entries.append(tuple(steps))
        initial = tuple(_int(n, 0, 2) for n in _array(obj["initial"], 4))
        return describe, InterleavingContract(file, node, other, _span(ev, other, peer), tuple(entries), initial, window)
    if fact == "completion_order":
        from .completion_order import CompletionContract, describe
        _shape(obj, "following")
        following = []
        for row in _array(obj["following"], 4):
            _shape(row, "start", "end")
            following.append(_span(ev, file, row))
        return describe, CompletionContract(file, node, tuple(following))
    if fact == "event_balance":
        from .event_balance import BalanceContract, describe
        _shape(obj, "events", "initial", "lower", "upper", "phase")
        phase = obj["phase"]
        _require(type(phase) is str and phase in ("before", "after", "exit"), "invalid event phase")
        anchors, deltas = [], []
        for row in _array(obj["events"], 16):
            _shape(row, "start", "end", "delta")
            anchors.append(_span(ev, file, row))
            deltas.append(_int(row["delta"], -(1 << 31), (1 << 31)-1))
        bounds = tuple(_int(obj[name], -(1 << 31), (1 << 31)-1)
                       for name in ("initial", "lower", "upper"))
        return describe, BalanceContract(file, node, tuple(anchors), tuple(deltas), *bounds, phase)
    if fact in ("event_protocol", "guarded_events", "alias_events"):
        from .event_protocol import ProtocolContract, describe
        if fact == "guarded_events":
            from .guarded_events import describe
        extra = ("tickets",) if fact == "alias_events" else ()
        if fact == "guarded_events" and "comparison" in obj:
            from .event_condition import describe
            _require(type(obj["comparison"]) is str and obj["comparison"] == "condition"
                     and obj.get("phase") == "before", "expected condition comparison before an if")
            extra += ("comparison",)
        if fact == "guarded_events" and "locals" in obj:
            from functools import partial
            _require(type(obj["locals"]) is str and obj["locals"]=="boolean",
                     "expected the Boolean local model")
            extra += ("locals",)
            describe = partial(describe, boolean_locals=True)
        declarations = None
        if fact == "alias_events" and "declarations" in obj:
            declarations = obj["declarations"]
            _require(type(declarations) is str and declarations == "go-int" and ev.language_of(file) == "go",
                     "expected Go integer declarations")
            extra += ("declarations",)
        returns = None
        if fact == "alias_events" and "returns" in obj:
            returns = obj["returns"]
            _require(type(returns) is str and returns in ("parameters", "forwarded"),
                     "expected parameter returns")
            extra += ("returns",)
        boolean_inputs = fact in {"guarded_events", "alias_events"} and "booleanInputs" in obj
        if boolean_inputs:
            from functools import partial
            _require(_flag(obj["booleanInputs"]) and ev.language_of(file) == "javascript",
                     "only JavaScript supports the explicit Boolean input assumption")
            extra += ("booleanInputs",)
            if fact == "guarded_events":
                describe = partial(describe, boolean_inputs=True)
        _shape(obj, "events", "initial", "allowed", "phase", *extra)
        phase = obj["phase"]
        _require(type(phase) is str and phase in ("before", "after", "exit"), "invalid event phase")
        anchors, rows = [], []
        for row in _array(obj["events"], 16):
            _shape(row, "start", "end", "next")
            anchors.append(_span(ev, file, row))
            rows.append(tuple(_int(n, 0, 7) for n in _array(row["next"], 8)))
        allowed = tuple(_int(n, 0, 7) for n in _array(obj["allowed"], 8))
        if fact == "alias_events":
            from .alias_events import AliasContract, describe
            tickets = tuple(_anchor(ev, file, entry) for entry in _array(obj["tickets"], 4))
            return describe, AliasContract(file, node, tickets, tuple(anchors), tuple(rows),
                                           _int(obj["initial"], 0, 7), allowed, phase, boolean_inputs, returns,
                                           declarations)
        return describe, ProtocolContract(file, node, tuple(anchors), tuple(rows),
                                          _int(obj["initial"], 0, 7), allowed, phase)
    if fact == "text_comparison":
        from .text_comparison import FullTextContract, describe
        _shape(obj, "required")
        _require(type(obj["required"]) is str and obj["required"] == "full-text",
                 "expected a full-text requirement")
        return describe, FullTextContract(file, node)
    if fact == "argument_origins":
        from .argument_origins import OriginContract, describe

        def point(anchor, source):
            _shape(anchor, "start", "end")
            return _span(ev, source, anchor)

        _shape(obj, "target", "pairs")
        target, callee = obj["target"], file
        if ev.language_of(file) == "go" and type(target) is dict and "file" in target:
            _shape(target, "file", "start", "end")
            callee = _file(target["file"])
            identifier = _span(ev, callee, target)
        else:
            identifier = point(target, file)
        pairs = []
        for pair in _array(obj["pairs"], 32):
            _shape(pair, "parameter", "source")
            pairs.append((point(pair["parameter"], callee), point(pair["source"], file)))
        return describe, OriginContract(file, node, identifier, tuple(pairs))
    if fact == "boxing":
        from .boxing import BoxingContract, describe
        _shape(obj, "performanceCritical", "maximum")
        _require(obj["performanceCritical"] is True, "expected a performance-critical region")
        return describe, BoxingContract(file, node, _int(obj["maximum"]))
    if fact == "sql_indexes":
        if "access" in obj:
            from .sql_ordered_prefix import Access, describe
            if type(obj["access"]) is str and obj["access"] == "ordered-range":
                from .sql_range_work import RangeWork
                _shape(obj, "access", "minKey", "maxKey", "rowsPerTuple", "maximumRows")
                lo = _int(obj["minKey"], -(2**31), 2**31-1)
                hi = _int(obj["maxKey"], lo, 2**31-1)
                return describe, RangeWork(file, node, lo, hi, _int(obj["rowsPerTuple"], 1),
                                            _int(obj["maximumRows"]))
            _shape(obj, "access")
            _require(type(obj["access"]) is str and obj["access"] == "ordered-prefix",
                     "expected ordered-prefix or ordered-range access model")
            return describe, Access(file, node)
        from .sql_indexes import IndexContract, describe
        _shape(obj, "rows", "largeAt", "maxExplicit")
        return describe, IndexContract(file, node, _int(obj["rows"]), _int(obj["largeAt"], 1),
                                       _int(obj["maxExplicit"]))
    if fact == "comparison_methods":
        from .comparison_methods import ComparisonContract, describe
        _shape(obj, "persistent")
        return describe, ComparisonContract(file, node, _flag(obj["persistent"]))
    if fact == "api_contracts":
        from .api_contracts import describe
        return describe, _api(ev, obj)
    if fact == "number_formats":
        from .number_formats import NumberFormatContract, describe
        _shape(obj, "expected")
        value = obj["expected"]
        if type(value) is str:
            _require(value in ("little", "big"), "expected a byte order or integer base")
        else:
            _int(value, 2, 36)
        return describe, NumberFormatContract(file, node, value)
    if fact == "array_ownership":
        from .array_ownership import IndependentCopy, describe
        _shape(obj, "source")
        _shape(obj["source"], "start", "end")
        return describe, IndependentCopy(file, node, _span(ev, file, obj["source"]))
    if fact == "size_measure" and "required" in obj:
        _shape(obj, "required")
        _require(type(obj["required"]) is str and obj["required"] == "whole-array",
                 "expected a whole-array size requirement")
        return None, obj["required"]
    if fact in {"data_models", "size_measure"}:
        from .data_models import DataModelContract
        if fact == "size_measure":
            from .size_measure import describe
        else:
            from .data_models import describe
        _shape(obj, "models")
        profiles = _array(obj["models"], 3)
        _require(all(type(name) is str and name in ("ILP32", "LP64", "LLP64") for name in profiles),
                 "unrecognized data model")
        return describe, DataModelContract(file, node, tuple(profiles))
    if fact == "record_comparison":
        from .record_comparison import RecordContract, describe
        _shape(obj, "record", "allComponents", "nonNull")
        _shape(obj["record"], "start", "end")
        return describe, RecordContract(file, node, _span(ev, file, obj["record"]),
                                        _flag(obj["allComponents"]), _flag(obj["nonNull"]))
    raise (InvalidInput if is_strict() else ValueError)("this fact does not take a contract")


def assess(view, file, start, end, fact, obj):
    """Validate a closed shape before doing analysis, including for inexact spans."""
    if fact=="sql_output_segments" and file in view.evaluator._sql_fragments:
        from .postgres_envelope import assess as envelope
        _bind(view.evaluator,file,None,fact,obj)
        if result := envelope(view,file,start,end):
            return result
    node = view.evaluator.exact_node(file, start, end)
    return assess_node(view, file, node, fact, obj)


def assess_node(view, file, node, fact, obj):
    """Reuse the already selected node. Missing selections still validate the contract."""
    return _assess_bound(view, file, node, fact, obj, *_bind(view.evaluator, file, node, fact, obj))


def _assess_bound(view, file, node, fact, obj, describe, requirement, event_plans=None):
    """Consume a just-validated contract bound to this node in this snapshot."""
    from .inspection import _detach, _detach_visits, _incomplete
    ev = view.evaluator
    if node is None or describe is None:
        result = view._render(file, [node], (fact,))[0]
        answer = result["facts"][fact]
        if fact == "argument_sources" and "choices" in obj:
            model = _text_model(obj["choices"])
            result["facts"][fact] = model.unknown("expected a complete text read")
        if fact == "guarded_events" and "comparison" in obj:
            from .event_condition import unknown
            result["facts"][fact] = unknown("expected a complete if selection")
        if fact == "storage_values" and "expected" in obj:
            answer["comparison"] = "unknown"
        if fact == "invocations" and answer["complete"]:
            lo, hi = int(answer["minCount"]), int(answer["maxCount"])
            answer["comparison"] = ("over-limit" if lo > requirement else "within-limit"
                                    if hi <= requirement else "crosses-limit")
        elif fact == "extensions" and answer["complete"]:
            from .portable_extensions import compare
            answer["comparison"] = dict(required=requirement, effect=compare(answer, requirement))
        elif fact == "size_measure" and answer["complete"]:
            # A pointer can have exactly the same width as a small array.
            # Compare the measured object, never a coincidence of byte sizes.
            answer["comparison"] = dict(required=requirement, measured=answer["objectKind"],
                                        matches=answer["objectKind"] == "array")
        return result

    lang = ev.language_of(file)
    compare_condition = fact == "guarded_events" and "comparison" in obj
    key_ranges = fact == "sql_predicate" and "column" in obj
    ordered_index = fact == "sql_indexes" and "access" in obj
    try:
        if fact == "stable_constraints":
            with strict_decisions():
                answer = describe(view, file, node, view._unit(enclosing(node), lang))
        elif compare_condition:
            with strict_decisions():
                unit = view._unit(enclosing(node), lang)
                answer = describe(view._ensure_flow(), file, node, unit, contract=requirement)
        elif key_ranges or ordered_index or (fact == "number_bits" and "budget" in obj):
            answer = describe(ev, file, node, contract=requirement)
        elif fact == "input_influence" and obj["model"] == "arguments":
            with strict_decisions():
                service = view._storage_callers(lang, obj.get("storage"))
                answer = describe(service, file, node, lang, contract=requirement)
        elif fact == "sql_output_segments":
            with strict_decisions():
                answer = describe(view._ensure_flow(),file,node,view._unit(ev.root_of(file),lang),contract=requirement)
        elif fact in ("return_region", "object_writes", "object_comparison"):
            with strict_decisions():
                answer = describe(view, file, node, lang, contract=requirement)
        elif fact == "loop_progress":
            with strict_decisions():
                answer = describe(view, file, node, lang, contract=requirement)
        elif fact == "value_schema":
            with strict_decisions():
                answer = describe(view, file, node, lang, contract=requirement)
        elif fact == "object_contract":
            with strict_decisions():
                answer = describe(view, file, node, lang, contract=requirement)
        elif fact == "class_hierarchy":
            with strict_decisions():
                answer = describe(view, file, node, lang, contract=requirement)
        elif fact in ("object_paths", "call_progress", "event_requirement", "text_shape", "text_structure", "text_acceptance", "input_influence"):
            with strict_decisions():
                unit = view._unit(enclosing(node), lang)
                answer = describe(view._ensure_flow(), file, node, unit, contract=requirement)
        elif fact == "argument_relation" and "dialect" in obj:
            answer = describe(ev, file, node, lang, contract=requirement)
        elif fact in ("argument_dependency", "argument_policy") and obj.get("selection") == "columns":
            answer = describe(ev, file, node, lang, contract=requirement)
        elif fact in ("argument_dependency", "argument_policy"):
            with strict_decisions():
                service = view._storage_callers(lang, obj.get("storage"))
                answer = describe(service, file, node, lang, contract=requirement)
        elif fact in ("call_contexts", "argument_relation", "argument_language", "argument_transfer", "handle_state"):
            with strict_decisions():
                answer = describe(view._ensure_callers(), file, node, lang, contract=requirement)
        elif fact == "object_sharing":
            with strict_decisions():
                answer = describe(view, file, node, lang, **requirement)
        elif fact == "routine_profile" and obj["group"] == "snapshot-results":
            with strict_decisions():
                answer = describe(node, lang, file=file, owners=view._result_owners, **requirement)
        elif fact in ("source_complexity", "routine_profile", "receiver_identity", "member_policy", "monitor_scope"):
            with strict_decisions():
                answer = describe(node, lang, **requirement)
        elif fact == "truth":
            with strict_decisions():
                answer = describe(ev, file, node, lang)
        elif fact == "argument_sources":
            with strict_decisions():
                unit = view._unit(enclosing(node), lang)
                if obj.get("effects") == "scalar-calls":
                    service = view._ensure_scalar_callers()
                else:
                    service = view._ensure_flow() if "choices" in obj else view._ensure_callers()
                if obj.get("boundary") == "snapshot":
                    answer = describe(service, file, node, unit, argument="selection" in obj,
                                      direct_names="resolution" in obj, eager="operators" in obj,
                                      by_name="callerIndex" in obj, linked="linkage" in obj, qualified="receiver" in obj,
                                      scalar_writes=obj.get("effects") == "scalar-writes",
                                      scalar_aliases=obj.get("effects") in ("scalar-aliases", "scalar-calls"),
                                      scalar_calls=obj.get("effects") == "scalar-calls",
                                      local_returns=obj.get("returns") == "locals",
                                      text_returns=obj.get("returns") == "text", accumulators="storage" in obj,
                                      snapshot_writers=obj.get("writes")=="snapshot",
                                      local_writers="writes" in obj)
                elif obj.get("returns") == "text":
                    answer = describe(service, file, node, unit, argument=True, text_returns=True,
                                      accumulators="storage" in obj, local_writers="writes" in obj)
                elif obj.get("returns") == "locals":
                    answer = describe(service, file, node, unit, argument="selection" in obj,
                                      eager="operators" in obj, local_returns=True)
                elif "operators" in obj:
                    answer = describe(service, file, node, unit, argument="selection" in obj, eager=True)
                elif "selection" in obj:
                    answer = describe(service, file, node, unit, argument=True)
                else:
                    answer = describe(service, file, node, unit)
                if "agreement" in obj:
                    from .origin_agreement import project
                    project(ev,answer)
                if "minParameter" in obj:
                    from .argument_bounds import project
                    project(ev, answer, obj)
        elif fact in ("input_transfer", "transfer_graph"):
            source, entry = requirement
            with strict_decisions():
                unit = view._unit(enclosing(node), lang)
                answer = describe(view._ensure_callers(), file, node, unit, entry_file=source, entry=entry)
        elif fact == "finite_assertions":
            unit = view._unit(enclosing(node), lang)
            view._ensure_flow()
            answer = view._local_query(fact, file, node, unit, assertion_options=requirement)
        else:
            unit = view._unit(enclosing(node), lang)
            flow = ev if fact=="sequence_boundary" else None if fact in {"loop_work", "sequence_state"} else view._ensure_flow()
            if event_plans is not None and fact in ("event_protocol", "event_balance"):
                answer = describe(flow, file, node, unit, contract=requirement, _plans=event_plans)
            else:
                answer = describe(flow, file, node, unit, contract=requirement)
    except (ValueError, RecursionError) as ex:
        transfer = fact in ("input_transfer", "transfer_graph")
        strict_issue = (transfer or compare_condition or key_ranges or ordered_index
                        or (fact == "boolean_outcomes" and type(obj.get("inputs")) is str)
                        or fact in ("argument_sources", "sql_output_segments", "sql_logic", "stable_constraints", "truth",
                                    "source_complexity", "routine_profile", "receiver_identity", "call_contexts", *OBSERVATIONS, "object_paths"))
        if strict_issue and not isinstance(ex, (ExpectedIssue, RecursionError)):
            raise
        reason = legacy_failure(ex)
        answer = _incomplete((fact,), reason)[fact]
        if compare_condition:
            from .event_condition import unknown
            answer = unknown(reason)
        if fact == "argument_sources" and "choices" in obj:
            answer = _text_model(obj["choices"]).unknown(reason)
        if fact == "text_shape":
            from .text_shape import unknown
            answer = unknown(reason)
        if fact == "text_acceptance":
            from .text_acceptance import unknown
            answer = unknown(reason)
        if fact == "text_structure":
            from .text_structure import unknown
            answer = unknown(reason)
        if fact == "input_influence":
            from .input_influence import unknown
            answer = unknown(reason)
        typed = (transfer or fact in (*OBSERVATIONS, "object_paths") and fact != "handle_state"
                 or fact == "argument_sources" and "choices" in obj)
        if typed and isinstance(ex, (Exhausted, RecursionError)):
            answer["status"] = "exhausted"
    if fact == "finite_assertions" and answer.get("complete"):
        answer = _detach_visits(answer)
    elif fact in ("argument_sources", "boolean_outcomes", "argument_dependency", "argument_policy"):
        # Selector projections expand private points. Graphs and Boolean
        # reports are fresh. Repeated dependency projections detach on hit.
        # No published container belongs to an Inspector or another request.
        pass
    elif fact != "sequence_state":
        answer = _detach(answer)
    return dict(file=file, language=lang, scope=list(view._scopes.describe(node, lang).names),
                facts={fact: answer}, **position(node))
