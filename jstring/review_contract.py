"""Apply one snapshot-independent option to each verified record selection."""
from .contracts import _bind
from .decisions import Request


# Snapshot-independent options, including bounded mask and transition tables.
# _bind validates the exact keys, types and alternatives for each fact.
_FIELDS = {
    "argument_sources": {"receiver", "linkage", "writes", "storage", "agreement", "helpers", "transforms", "boundary", "returns", "choices", "selection", "resolution", "effects", "operators",
                         "callerIndex", "minParameter", "maxParameter", "minAllowed", "maxAllowed"},
    "boolean_outcomes": {"inputs", "nulls"},
    "guarded_range": {"receiver", "observer", "arithmetic", "scale", "offset", "callers", "helpers", "selection", "argument", "column", "minParameter", "maxParameter", "minAllowed", "maxAllowed"},
    "condition_state": {"basis", "operator", "threshold", "arithmetic", "property", "minParameter", "maxParameter", "column", "helpers", "callers"},
    "integer_contract": {"receiver", "domains", "constraints", "helpers", "callers"},
    "result_use": {"property", "receiver", "callers"},
    "definition_use": {"property", "selection"},
    "evaluation_gate": {"inputs", "expected", "receiver", "scope"},
    "expression_reuse": {"model", "property", "helpers"},
    "argument_uniqueness": {"model", "inputs", "domains", "arity", "positions", "helpers", "callers", "receiver"},
    "local_scope": {"property", "selection"},
    "switch_dispatch": {"property", "domains"},
    "handler_response": {"property", "action"},
    "object_writes": {"marker", "writer", "helpers", "branches"},
    "object_comparison": {"expect", "helpers"},
    "exception_declaration": {"property"},
    "optional_value": {"provider", "argument", "helpers", "inputs", "callers"},
    "definite_assignment": {"argument", "inputs", "expect"},
    "text_window": {"expect", "argument", "prefix", "dialect", "helpers"},
    "pointer_origin": {"selection", "argument", "inputs", "originArgument", "expect"},
    "boolean_contract": {"inputs", "nulls", "relation", "expected"},
    "stable_constraints": {"copies"},
    "invocations": {"maximum"},
    "text_structure": {"field","reserved","dialect","nulls","helpers", "transforms", "model", "alphabet", "initial", "transitions", "accepting", "token", "quote", "escape", "open", "close"},
    "input_influence": {"receiver", "domains", "callers", "selection", "helpers", "transforms", "alphabet", "initial", "transitions", "accepting", "outputMask", "storage", "model", "mask", "nulls", "symbol", "region", "minimum",
                        "check", "token", "quote", "escape", "open", "close"},
    "sequence_boundary": {"branches","model","helpers","start","marker","countIndex","extent","selection","countArgument"},
    "object_paths": {"storage", "dispatch", "scope", "entry", "observer"},
    "text_acceptance": {"literals", "helpers", "transforms", "actual", "expected", "relation", "nulls"},
    "text_shape": {"helpers", "transforms", "region", "symbol", "minimum"},
    "argument_dependency": {"entry", "entryFile", "inputMask", "outputMask", "conditions", "selection", "storage", "writes", "inputs"},
    "argument_policy": {"model", "abi", "event", "format", "index", "tolerance", "dialect", "domains", "allowedTuples", "inputMask", "outputMask", "entry", "entryFile", "allow", "baseline", "conditions", "selection", "storage", "writes", "inputs"},
    "argument_transfer": {"receiver","guardInputs","writes","entry","entryFile","inputMask","outputMask","where","storage","letters","conditions"},
    "argument_language": {"flags","joins","inputs","linkage","identity","receiver","guardInputs","writes","model","selection","question","entry","entryFile","inputMask","conditions","storage","letters","alphabet","accepting","initial","transitions"},
    "argument_relation": {"model", "minParameter", "maxParameter", "unit", "extra", "forms", "fixed", "countIndex", "dialect", "nulls", "entry"},
    "return_region": {"model","minParameter","maxParameter"},
    "loop_progress": {"model","minParameter","maxParameter","maximum","operation","summary"},
    "value_schema": {"index","schema","layout","constructors","flow"},
    "object_contract": {"model","index","flow","keyInputs","allowedKeys","handles"},
    "class_hierarchy": {"model","maximum","base","method","arity"},
    "call_progress": {"model"},
    "event_requirement": {"target","initial","events","allowed","booleanInputs","classify","helpers"},
    "monitor_scope": {"model"},
    "member_policy": {"model"},
    "object_sharing": {"helpers", "branches", "origin", "originArgument", "selection", "argument"},
    "handle_state": {"model", "entry", "check", "derive", "refresh", "mark", "withdraw", "acquire", "use", "release", "otherAcquire", "otherRelease", "clear", "maximum", "allowed", "transitions", "branches", "classify", "exits"},
    "call_contexts": {"query","open","close","read","write","enter","leave","protection","modifier","ownerType","receiver","model", "entry", "entryFile", "other", "otherFile", "register", "branches", "operation"},
    "receiver_identity": {"model"},
    "routine_profile": {"group"},
    "source_complexity": {"metric", "maximum"},
    "truth": {"model"},
    "number_bits": {"required", "scope", "budget"},
    "sql_output_segments": {"dialect", "sources"},
    "sql_logic": {"dialect", "builtins", "projection"},
    "sql_indexes": {"access", "minKey", "maxKey", "rowsPerTuple", "maximumRows"},
}
_WINDOW = 256


def validate(facts, contract):
    if len(facts)==1 and facts[0] in ("event_requirement","argument_language","argument_transfer","value_schema","object_contract","guarded_range","condition_state","integer_contract","result_use","definition_use","evaluation_gate","expression_reuse","argument_uniqueness","local_scope","switch_dispatch","handler_response","object_writes","object_comparison","exception_declaration","optional_value","definite_assignment","text_window","pointer_origin","boolean_contract") and type(contract) is dict:
        _, options = _bind(None, None, None, facts[0], contract)
        return options
    if len(facts)==1 and facts[0]=="text_acceptance" and type(contract) is dict:
        _, bound = _bind(None, None, None, facts[0], contract)
        return bound.options
    if (len(facts) == 1 and type(contract) is dict and
            (facts[0] == "text_structure" and contract.get("model") == "dfa" or
             facts[0] == "input_influence" and contract.get("model") in ("structure", "sql-structure")
             and contract.get("check") == "dfa")):
        # Validation strips optional helper switches. Retain those switches for
        # the actual review and isolate the nested transition rows first.
        _, checked = _bind(None, None, None, facts[0], contract)
        return dict(contract, transitions=checked["transitions"])
    if (len(facts) == 1 and type(contract) is dict and
            (facts[0], contract.get("model")) in (("input_influence","integers"),("handle_state", "typestate"),("handle_state","keyed"),
                                                    ("argument_policy", "finite-choices"),
                                                    ("argument_relation", "linear"),
                                                    ("argument_relation", "multiaffine"))):
        # The binder validates the bounds before copying the nested rows.
        _, snapshot = _bind(None, None, None, facts[0], contract)
        return snapshot
    if (len(facts) != 1 or type(facts[0]) is not str or facts[0] not in _FIELDS
            or type(contract) is not dict or not contract.keys() <= _FIELDS[facts[0]]
            or any(type(k) is not str or type(v) not in (int, str) and
                   not (facts[0] == "argument_policy" and k in ("allow", "baseline")
                        and type(v) is list and len(v) <= 8) for k, v in contract.items())):
        raise ValueError("expected one supported review fact and scalar contract options")
    # Snapshot before consuming possibly lazy user-supplied record iterators.
    options = {k: v.copy() if type(v) is list else v for k, v in contract.items()}
    # These forms never read a source during validation. Discard any temporary
    # binding. Each real selection gets its own node, file and strict decision.
    _bind(None, None, None, facts[0], options)
    return options


def evaluate(inspector, file, pending, fact, options, *, alignment=None):
    """Share one decision per interval under one contract and immutable view."""
    answers = dict.fromkeys(site.span for site, _ in pending)
    spans = list(answers)
    for start in range(0, len(spans), _WINDOW):
        part = spans[start:start + _WINDOW]
        requests = [Request(file, a, b, fact, options) for a, b in part]
        if alignment is None:
            results = inspector.decide_many(requests)
        else:
            from .decisions import decide_many
            results = decide_many(inspector, requests, _alignment=alignment)
        for span, decision in zip(part, results, strict=True):
            if decision.answer is None:
                # Neither a missing exact node nor an exhausted solver can
                # fall back to an ordinary fact with different assumptions.
                answers[span] = {fact: dict(complete=False, status=decision.reason.value,
                                            reasons=[decision.reason.value, *decision.diagnostics])}
            else:
                answers[span] = decision.answer["facts"]
    return (answers[site.span] for site, _ in pending)
