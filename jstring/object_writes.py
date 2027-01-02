"""Did a designated role write an object after it was marked read-only?"""
import re

from .alias_state import Limit, bits
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved
from .event_order import _Unknown
from .object_sharing import _LANGS, _bounded, _need, _observation
from .shape_schema import digest
from .structure import FUNCTIONS, enclosing, position

_NOTES = [
    "ordinary direct calls in the chosen source scope, observation reached without hidden effects",
    "the marker is a pure annotation on an array and its then-reachable objects",
    "an element assignment is a write even if the previous value is restored",
    "a named role includes all calls below a resolved function with that declaration name",
    "the observation itself is excluded, no claim about callers or access control",
]


def bind(obj):
    from .contracts import _shape, _require
    _require(type(obj) is dict, "expected a write observation")
    names = ("marker", "writer") if "writer" in obj else ("marker",)
    if "branches" in obj:
        _require(obj["branches"] in ("booleans","zero-tests"), "expected a supported input domain")
        _shape(obj, *names, "helpers", "branches")
    else:
        _shape(obj, *names, "helpers")
    _require(obj["helpers"] in ("locals", "snapshot")
             and all(type(obj[k]) is str and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", obj[k])
                     for k in names) and obj["marker"] != obj.get("writer"),
             "expected distinct marker and writer names and local or snapshot helpers")
    return dict(obj)


def unknown(reason):
    return dict(kind="object-writes", status="unsupported", complete=False, comparison="unknown",
                reasons=[reason], assumptions=[])


def _id(bit):
    return bit.bit_length() - 4


class Watch:
    def __init__(self, policy):
        self.marker, self.protected, self.cells = None, 0, None
        self.writes, self.matches = [], []
        self.any_role = "writer" not in policy
        self.entered = self.any_role

    def mark(self, vm, value, at):
        _need(self.marker is None and value in vm.sizes, "expected one marker on a known array")
        from .sharing_views import visible, protected_cells
        self.protected = visible(vm).reachable(value)
        if vm.lang == "go":
            self.cells = protected_cells(vm, self.protected)
        self.marker = dict(site=at, root=_id(value), protected=[_id(b) for b in bits(self.protected)])

    def enter(self, op, caller, parent):
        role = op["writerRole"]
        _need(type(role) is bool and (not self.any_role or not role))
        self.entered |= role
        caller["writerRole"] = role
        return parent or role

    def put(self, frame, at, owner, key, method=None):
        _bounded(len(self.writes) < 128)
        active = self.any_role or frame.controlled
        protected = (owner, key) in self.cells if self.cells is not None else owner & self.protected
        if active and protected:
            self.matches.append(len(self.writes))
        self.writes.append(dict(frame=frame.number, at=at, target=_id(owner), index=int(key),
                                inRole=active, afterMarker=self.marker is not None))
        if owner in frame.vm.fields:
            self.writes[-1]["field"] = frame.vm.fields[owner][int(key)]
        if method is not None:
            self.writes[-1]["method"] = method

    def proof(self, vm):
        _need(self.marker is not None, "missing read-only annotation before observation")
        _need(self.entered, "named writer declaration not reached")
        if vm.views:
            self.marker["protectedCells"] = sorted([_id(v), int(k)] for v,k in self.cells)
        extra = dict(decisions=vm.decisions) if vm.decisions else {}
        return dict(marker=self.marker, objects=vm.records, calls=vm.calls, writes=self.writes, **extra,
                    matchingWrites=self.matches, comparison="present" if self.matches else "absent")


def replay(f, lang, file, policy, *, redact=False):
    from .sharing_program import prepare
    watch = Watch(policy)
    vm, _, _ = prepare(f, lang, file, watch=watch, mode=policy["helpers"], redact=redact)
    return watch.proof(vm)


def describe(view, file, node, lang, *, contract, _prefix=None, _inputs=None):
    from .sharing_lower import prefix_program
    try:
        fn = enclosing(node)
        _need(lang in _LANGS and fn and fn.type in FUNCTIONS and not fn.has_error,
              "expected an array observation in a supported function")
        stmt, exprs, _ = _observation(node, lang, "argument", 0)
        if "branches" in contract:
            from . import storage_branches
            inner = {k:v for k,v in contract.items() if k != "branches"}

            def one(prefix, inputs=None):
                return describe(view, file, node, lang, contract=inner, _prefix=prefix, _inputs=inputs)
            return storage_branches.describe(fn, lang, stmt, node, "object-writes", one, unknown,
                                             contract["branches"], view.evaluator, file, forward=True)
        name = node.child_by_field_name("name" if lang == "java" else "function")
        _need(name.text != contract["marker"].encode(), "expected an observation after the marker")
        root = prefix_program(view, file, lang, fn, stmt, exprs, contract["helpers"], prefix=_prefix, policy=contract)
        if _inputs is not None:
            root.data["inputs"] = _inputs
        data = dict(kind="object-writes", status="solved", complete=True, reasons=[], policy=contract,
                    scope=position(fn), site=position(node), helperTrace=root.data, assumptions=_NOTES[:])
        data.update(replay(data, lang, file, contract, redact=True))
        data["evidenceTag"] = digest(data)
        return data
    except (Exhausted, IndexLimit, Limit, RecursionError):
        return dict(unknown("object write limit exceeded"), status="exhausted")
    except (_Unknown, Unresolved, Unsupported) as exc:
        return unknown(str(exc) or "unsupported write observation")


def check(f, side, path, *, inputs=None):
    if "branches" in f:
        from .storage_branches import check as case_check
        return case_check(f, side, path, check)
    from .review_sharing import _point, _inside
    if f.get("comparison") == "present":
        return "write-witness", None
    try:
        policy = bind(f["policy"])
        _need("branches" not in policy and f["helperTrace"].get("inputs") == inputs)
        at = f["site"]
        _need(_point(at, path) and at["line"] == side["line"] and at["byteOffset"] == side["byteOffset"]
              and _point(f["scope"], path) and _inside(at, f["scope"]) and f["assumptions"] == _NOTES
              and f["evidenceTag"] == digest({k:v for k,v in f.items() if k != "evidenceTag"}))
        proof = replay(f, side["language"], path, policy)
        _need(proof["comparison"] == "absent" and digest(proof) == digest({k:f[k] for k in proof}))
        return None, policy
    except (KeyError, IndexError, TypeError, ValueError, AttributeError, RecursionError, Limit):
        return "unverified", None


def brief(f, info):
    info.update(conditional=True, comparison=f["comparison"], markerLine=f["marker"]["site"]["line"],
                helperCount=len(f["calls"]), writeCount=len(f["writes"]), tracked=len(f["marker"]["protected"]))
    spots = []
    for index in f["matchingWrites"][:8]:
        row = f["writes"][index]
        item = dict(line=row["at"]["line"], frame=row["frame"], index=row["index"])
        if "method" in row:
            item["method"] = row["method"]
        if "field" in row:
            item["field"] = row["field"]
        if row["frame"] and f["policy"]["helpers"] == "snapshot":
            from .range_links import path
            item["file"] = path(f["calls"][row["frame"]-1]["targetFile"])
        spots.append(item)
    info.update(writeSites=spots, omittedWrites=len(f["matchingWrites"])-len(spots))
