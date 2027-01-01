"""Source-free discovery of query names and explicit record review options."""

from .decision_errors import Reason
from .decisions import _REQUIRED
from .inspection import DEFAULT_FACTS, FACTS, STANDARD, STRUCTURAL
from .review_contract import _FIELDS


# Illustrative alternatives, checked against review_contract.validate in tests.
# Binding them here would load analysis implementations just to list names.
_EXAMPLES = {
    "argument_sources": [
        {"boundary": "function", "selection": "argument", "agreement": "expressions"},
        {"boundary": "snapshot", "returns": "locals", "selection": "argument", "resolution": "direct-names",
         "operators": "eager", "callerIndex": "by-name", "agreement": "expressions"},
        {"boundary": "function", "selection": "argument", "returns": "text"},
        {"boundary": "snapshot", "selection": "argument", "returns": "text", "agreement": "expressions",
         "resolution": "direct-names", "callerIndex": "by-name"},
        {"boundary": "snapshot", "selection": "argument", "returns": "text", "storage":"accumulators",
         "resolution": "direct-names", "callerIndex": "by-name", "agreement":"expressions"},
        {"boundary":"snapshot","selection":"argument","returns":"text","storage":"accumulators",
         "writes":"local","resolution":"direct-names","callerIndex":"by-name","agreement":"expressions"},
        {"returns": "parameters"},
        {"boundary": "function"},
        {"boundary": "function", "returns": "expressions"},
        {"boundary": "function", "returns": "locals", "selection": "argument", "operators": "eager"},
        {"boundary": "snapshot", "returns": "locals", "selection": "argument", "operators": "eager",
         "resolution": "direct-names", "callerIndex": "by-name"},
        {"boundary": "function", "choices": "boolean-text"},
        {"boundary": "function", "choices": "composed-text"},
        {"boundary": "function", "choices": "composed-text", "helpers": "locals", "transforms": "literal"},
        {"boundary": "function", "selection": "argument"},
        {"boundary": "function", "returns": "expressions", "selection": "argument"},
        {"boundary": "snapshot", "returns": "locals", "selection": "argument", "operators": "eager",
         "resolution": "direct-names", "callerIndex": "by-name",
         "minParameter": 0, "maxParameter": 7, "minAllowed": 0, "maxAllowed": 15},
        {"boundary": "snapshot", "returns": "expressions"},
        {"boundary": "snapshot", "returns": "expressions", "selection": "argument"},
        {"boundary": "snapshot", "returns": "expressions", "resolution": "direct-names"},
        {"boundary": "snapshot", "returns": "expressions", "selection": "argument", "resolution": "direct-names"},
        {"boundary": "snapshot", "returns": "expressions", "selection": "argument",
         "resolution": "direct-names", "effects": "scalar-writes"},
        {"boundary": "function", "selection": "argument", "operators": "eager"},
        {"boundary": "snapshot", "returns": "expressions", "selection": "argument", "operators": "eager"},
        {"boundary": "snapshot", "returns": "expressions", "selection": "argument",
         "resolution": "direct-names", "effects": "scalar-aliases"},
        {"boundary": "snapshot", "returns": "expressions", "selection": "argument",
         "resolution": "direct-names", "effects": "scalar-calls"},
        {"boundary": "snapshot", "returns": "expressions", "selection": "argument",
         "resolution": "direct-names", "callerIndex": "by-name"},
    ],
    "boolean_outcomes": [
        {"inputs": "parameters"},
        {"inputs": "columns", "nulls": "possible"},
        {"inputs": "columns", "nulls": "absent"},
    ],
    "stable_constraints": [{"copies": "composed"}, {"copies": "piecewise"}],
    "invocations": [{"maximum": 2}],
    "text_structure": [{"model":"json-syntax"},{"model":"json-object"},{"model":"json-duplicates"},
                       {"model":"json-first-last"},{"model":"json-reserved","field":"ink","reserved":"staff"},
                       {"model":"json-syntax","dialect":"postgresql","nulls":"excluded"},
                       {"model":"dfa", "alphabet":"~", "initial":0, "accepting":"01",
                        "transitions":[[1,0],[0,1]]},
                       {"model": "leader", "token": "@", "helpers": "locals", "transforms": "literal"},
                       {"model": "separator", "token": "||", "quote": "'", "escape": "^"},
                       {"model": "leader", "token": "@"},
                       {"model": "quote", "quote": "'", "escape": "^"},
                       {"model": "escape", "escape": "^"},
                       {"model": "balance", "open": "[", "close": "]", "quote": "'", "escape": "^"}],
    "input_influence": [{"model":"structure", "check":"dfa", "mask":1, "alphabet":"~", "initial":0,
                         "accepting":"01", "transitions":[[1,0],[0,1]]},
                        {"model": "arguments", "mask": 1, "outputMask": 1, "storage": "indexed"},
                        {"model": "text", "mask": 3}, {"model": "length", "mask": 1},
                        {"model": "text", "mask": 1, "helpers": "locals", "transforms": "literal"},
                        {"model": "boolean", "mask": 1}, {"model": "returns", "mask": 1},
                        {"model": "structure", "check": "balance", "mask": 1,
                         "open": "[", "close": "]", "quote": "'", "escape": "^"},
                        {"model": "structure", "check": "leader", "token": "@", "mask": 1},
                        {"model": "sql-boolean", "nulls": "possible", "mask": 1},
                        {"model": "sql-text", "nulls": "possible", "mask": 1},
                        {"model": "sql-length", "nulls": "possible", "mask": 1},
                        {"model": "sql-structure", "nulls": "possible", "mask": 1, "check": "dfa",
                         "alphabet": "~", "initial": 0, "accepting": "01", "transitions": [[1,0],[0,1]]},
                        {"model": "symbol", "symbol": "~", "region": "leading", "minimum": 1, "mask": 1}],
    "object_paths": [{"scope": "members"}, {"scope": "completion"}, {"scope": "cycles"}, {"scope": "iteration"}, {"storage": "indexed"}, {"dispatch": "allocated"},
                     {"storage": "indexed", "dispatch": "allocated"}],
    "text_acceptance": [
        dict(actual=dict(kind="rewrite", steps=[dict(op="normalize",form="NFC"),
                                             dict(op="replace",scope="first",old="☆",new="")],
                         test=dict(kind="pattern",pattern="[^☆]+")),
             expected=dict(kind="pattern",pattern=".+"), relation="different"),
        dict(actual=dict(kind="counted",pattern="^[a-z]{2,6}$"),
             expected=dict(kind="pattern",pattern="[a-z]+"), relation="missing"),
        dict(actual=dict(kind="allow",case="exact",words=["ochre","blue"]),
             expected=dict(kind="pattern",pattern="red|blue"),relation="excess"),
        dict(actual=dict(kind="pattern",pattern="blue"),
             expected=dict(kind="deny",case="ascii",words=["red"]),relation="missing",nulls="possible"),
        dict(actual=dict(kind="pattern",pattern="(blue|red)"),
             expected=dict(kind="pattern",pattern="red"),relation="different",helpers="locals",transforms="literal")],
    "text_shape": [{"region": r, "symbol": "~", "minimum": 2}
                   for r in ("any", "leading", "trailing", "interior")] + [
        {"region": "any", "symbol": "~", "minimum": 2, "helpers": "locals", "transforms": "literal"}],
    "argument_dependency": [dict(entry="draw", inputMask=1, outputMask=5),
                            dict(entry="palette", inputMask=1, outputMask=2, selection="columns"),
                            dict(entry="draw", inputMask=1, outputMask=2, storage="indexed"),
                            dict(entry="draw", inputMask=1, outputMask=1, storage="fields"),
                            dict(entry="draw", inputMask=1, outputMask=1, storage="fields", writes="local", inputs="parameters-and-fields"),
                            dict(entry="draw", inputMask=1, outputMask=1, selection="return"),
                            dict(entry="draw", inputMask=1, outputMask=1, conditions="observation"),
                            dict(entry="draw", inputMask=1, outputMask=1, conditions="outcomes"),
                            dict(entry="draw", entryFile="src/panel.py", inputMask=3, outputMask=2, conditions="definitions")],
    "argument_policy": [dict(entry="draw", allow=[1, 2], baseline=[3, 2]),
                        dict(entry="draw", entryFile="drawing.py", storage="indexed",
                             conditions="definitions", allow=[0]),
                        dict(entry="draw", storage="fields", writes="local", inputs="parameters-and-fields", allow=[2]),
                        dict(entry="swatch", allow=[1, 2], selection="columns")],
    "argument_transfer": [dict(entry="paint", inputMask=1, outputMask=2,
                               where=[dict(argument=0, op="eq", value="page")]),
                          dict(entry="paint", entryFile="scene.py", inputMask=1, outputMask=2,
                               where=[dict(argument=0, op="starts", value="a")],
                               storage="accumulators", letters="ab", conditions="local")],
    "argument_language": [
        dict(model="text",selection="argument",question="changes",entry="paint",inputMask=1),
        dict(model="dfa",selection="sequence",question="changes",entry="paint",entryFile="Panel.py",inputMask=1,alphabet="~",
             transitions=[[1,0],[0,1]],initial=0,accepting="01"),
        dict(model="dfa",selection="sequence",question="possible",conditions="local",alphabet="~",
             transitions=[[1,0],[0,1]],initial=0,accepting="01"),
        dict(model="dfa",selection="argument",question="possible",storage="accumulators",alphabet="~",
             transitions=[[1,0],[0,1]],initial=0,accepting="01"),
        dict(model="dfa",selection="argument",question="changes",alphabet="~",initial=0,
             transitions=[[1,0],[0,1]],accepting="01"),
        dict(model="dfa",selection="sequence",question="possible",letters="~a",alphabet="~",initial=0,
             transitions=[[1,0],[0,1]],accepting="01")],
    "argument_relation": [dict(model="index", minParameter=0, maxParameter=10),
                          dict(model="window", minParameter=0, maxParameter=10),
                          dict(model="window", minParameter=0, maxParameter=10,
                               dialect="postgresql", nulls="excluded", entry="sheet"),
                          dict(model="tail", minParameter=0, maxParameter=3, countIndex=1, fixed=2, unit=2, extra=1),
                          dict(model="storage", minParameter=0, maxParameter=10, unit=3, extra=2),
                          dict(model="multiaffine", minParameter=1, maxParameter=4, forms=[[1, -1, 0]]),
                          dict(model="linear", minParameter=0, maxParameter=10,
                               forms=[[1, -1, 0, 0], [-1, 0, 1, -1]])],
    "return_region": [dict(model=m, minParameter=0, maxParameter=1) for m in ("automatic", "element")],
    "loop_progress": [dict(minParameter=0, maxParameter=5, **opts) for opts in (
                       dict(model="inputLimit", maximum=3), dict(model="recurrence"),
                       dict(model="bodyUpdate"), dict(model="operation", operation="mark"))] +
                     [dict(model="inputLimit", minParameter=0, maxParameter=30000, maximum=100, summary="ranges")],
    "value_schema": [dict(index=0, schema={"type": "object", "required": ["ink"]}),
                     dict(index=0, schema={"type":"object"},flow=dict(helpers="direct",booleanInputs=[0])),
                     *(dict(index=0, schema={"type":"array"}, layout=layout)
                       for layout in ("java-collections","go-composite","sqlite-json")),
                     *(dict(index=0, schema={"type":"array"}, layout=layout, constructors=dict(
                         object="record",array="series",integer="whole",string="text",boolean="flag",null="blank"))
                       for layout in ("counted","pairs"))],
    "object_contract": [dict(model="defaultFields",index=0,flow=dict(helpers="direct",booleanInputs=[0]))],
    "class_hierarchy": [dict(model="parentCall",base="Panel",method="draw",arity=1)] +
                       [dict(model=m, base="Panel") for m in ("ancestry","privateFields")] +
                       [dict(model=m, maximum=2) for m in ("depth", "children")] +
                       [dict(model=m) for m in ("concreteBases", "parentDestructor", "virtualDestructor", "destructorAccess")],
    "call_progress": [dict(model="boolean")],
    "event_requirement": [dict(target="show", initial=0, allowed=[1], events={"shade":[1,1]}),
                          dict(target="show", initial=0, allowed=[1], events={"stamp":[[0,0],[1,1]]},
                               booleanInputs=True, classify="markers"),
                          dict(target="show", initial=0, allowed=[1], events={"stamp":[[0,0],[1,1]]},
                               helpers="direct")],
    "monitor_scope": [dict(model=m) for m in ("shared", "monitor", "common", "singleton", "double")],
    "member_policy": [dict(model=m) for m in ("package", "open", "variable", "inner", "copy", "persist", "publicUse")],
    "object_sharing": [dict(origin="palette", selection="argument", argument=0),
                       dict(origin="palette", selection="return")],
    "handle_state": [{"model": mode, "acquire": "issue", "use": "color", "release": "retire"}
                     for mode in ("released-use", "lost-reference", "double-release", "outstanding-end")] + [
        dict(model="release-exit",acquire="issue",release="retire",use="color",branches="zero-tests"),
        dict(model="wrong-family", acquire="issue", use="color", release="retire",
             otherAcquire="mix", otherRelease="drain"),
        dict(model="uncleared-release", acquire="issue", use="color", release="retire", clear="wipe"),
        dict(model="typestate", acquire="issue", use="color", release="retire", allowed=2,
             transitions={"prepare":[1, 1], "reset":[0, 0]}),
        dict(model="typestate", acquire="issue", use="color", release="retire", allowed=2,
             transitions={"prepare":[1, 1], "reset":[0, 0]}, branches="zero-tests"),
        dict(model="typestate", acquire="issue", use="color", release="retire", allowed=2,
             transitions={"prepare":[1, 1]}, classify="markers"),
        dict(model="peak-cost", acquire="issue", use="color", release="retire", maximum=10)] + [
        dict(model=mode, acquire="issue", use="color", release="retire", branches="zero-tests", **extra)
        for mode, extra in (("released-use", {}), ("lost-reference", {}), ("outstanding-end", {}),
                            ("double-release", {}), ("wrong-family", {"otherAcquire":"mix", "otherRelease":"drain"}),
                            ("uncleared-release", {"clear":"wipe"}), ("peak-cost", {"maximum":10}))] + [
        dict(model="double-release", acquire="issue", use="color", release="retire",
             branches="zero-tests", classify="markers"),
        dict(model="views", check="expired-view", acquire="issue", use="color", release="retire",
             derive="crop", refresh="refresh", branches="zero-tests"),
        dict(model="views", check="live-views", acquire="issue", use="color", release="retire",
             derive="crop", refresh="refresh", withdraw="erase"),
        dict(model="views", check="prior-views", acquire="issue", use="color", release="retire",
             derive="crop", refresh="refresh", withdraw="erase", mark="stamp", branches="zero-tests", classify="markers")],
    "call_contexts": [{"model": "entry", "entry": "tick"}, {"model": "reentry", "entry": "tick"},
                      {"model": "shared-target", "entry": "tick", "other": "peer"},
                      {"model": "shared-target", "entry": "tick", "other": "peer",
                       "entryFile": "panel.py", "otherFile": "brush.py"}],
    "receiver_identity": [{"model": "cpp-this"}],
    "routine_profile": [dict(group=g) for g in ("all", "control", "switches", "exceptions", "comparisons", "calls", "results", "snapshot-results")],
    "source_complexity": [{"metric": "cyclomatic", "maximum": 4},
                          {"metric": "halstead-volume", "maximum": 20}],
    "truth": [{"model": "java32"}],
    "number_bits": [
        {"required": "mathematical-integer"},
        {"required": "mathematical-integer", "scope": "expression"},
        {"required": "mathematical-integer", "scope": "expression", "budget": "subtree"},
    ],
    "sql_output_segments": [dict(dialect="postgresql", sources="bindings")],
    "sql_logic": [
        {"dialect": "sqlite", "builtins": "standard"},
        {"dialect": "sqlite", "builtins": "standard", "projection": "selected"},
    ],
    "sql_indexes": [{"access": "ordered-prefix"},
                    {"access": "ordered-range", "minKey": 0, "maxKey": 99, "rowsPerTuple": 1, "maximumRows": 1000}],
}


def capabilities(fact: str | None = None) -> dict:
    from copy import deepcopy
    if fact is not None and fact not in FACTS:
        raise ValueError("expected one supported fact name")
    names = FACTS if fact is None else (fact,)
    return {
        "facts": list(names),
        "defaults": {
            "inspect": [name for name in names if name in DEFAULT_FACTS],
            "reviewUnits": [name for name in names if name in STRUCTURAL],
            "reviewRecords": [],
        },
        "bundles": {"all": [name for name in names if name in STANDARD], "full": list(names)},
        "decide": {
            "reasons": [reason.value for reason in Reason],
            "requiresContract": [name for name in names if name in _REQUIRED],
        },
        "reviewContracts": {
            name: {
                "fields": sorted(_FIELDS[name]),
                "examples": deepcopy(_EXAMPLES[name]),
            }
            for name in names if name in _FIELDS
        },
    }
