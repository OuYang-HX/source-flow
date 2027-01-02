"""Exact dependence of a word predicate on a named group of entry inputs."""
from .argument_dependency import indices
from .argument_sources import _at
from .call_contexts import _IDENTIFIER, _Paths
from .decision_errors import Exhausted, Unsupported
from .direct_calls import parameters

NOTE = ("vary only selected text slots of the named entry, keep one caller tuple and "
        "all other input words fixed, both observations must occur")
KEYS = ("entry","entryFile","inputMask","receiver")


def options(obj):
    from .contracts import _file, _require
    _require(obj.get("question")=="changes" and type(obj.get("entry")) is str
             and _IDENTIFIER.fullmatch(obj["entry"]) and type(obj.get("inputMask")) is int
             and 1<=obj["inputMask"]<=255, "expected a named entry and a nonempty mask for changes")
    if "receiver" in obj:
        _require(type(obj["receiver"]) is str and obj["receiver"]=="exact","expected an exact receiver")
    if "entryFile" in obj:
        _file(obj["entryFile"])
    return {k:obj[k] for k in KEYS if k in obj}


def attach(query,contract):
    service = query.callers
    if query.text_links:
        file = contract.get("entryFile",query.file)
        decl = query.text_links.entry(file,contract["entry"])
    else:
        paths = _Paths(service,query.file,query.unit.lang)
        file,decl = paths.entry(contract,"entry")
        query.search = paths.search
        query.current = paths.current
    if decl.descendant_count>4096 or decl.end_byte-decl.start_byte>262144:
        raise Exhausted("text entry declaration limit exceeded")
    slots = [_at(file,p) for p in parameters(decl,service.ev.language_of(file))]
    indices(contract["inputMask"],len(slots))
    query.boundary = file,decl
    return dict(inputMask=contract["inputMask"],entry=_at(file,decl),parameters=slots)


def validate(f):
    from .review_dependency import _inside
    return (f.get("question")=="changes" and NOTE in f["assumptions"]
            and _inside(f.get("entry"),f.get("parameters")) and type(f.get("inputMask")) is int
            and type(f.get("usedMask")) is int
            and type(f.get("influence")) is list and all(type(b) is bool for b in f["influence"])
            and type(f.get("fixedCases")) is list and all(type(n) is int for n in f["fixedCases"]))


class Inputs:
    def __init__(self,nodes,spec):
        if spec.get("inputs")=="open":
            from .open_words import discover
            self.origins,self.positions = discover(nodes)
            self.mask = self.used = (1<<len(self.origins))-1
            self.influence,self.counts = [],[]
            return
        slots,self.mask = spec["parameters"],spec["inputMask"]
        indices(self.mask,len(slots))
        self.positions = {}
        self.used = 0
        self.influence = []
        self.counts = []
        for k,node in enumerate(nodes):
            if node["kind"]!="parameter":
                continue
            i = node.get("index")
            if type(i) is not int or not 0<=i<len(slots) or slots[i]!=node["site"]:
                raise Unsupported("open text origin outside the declared entry")
            self.positions[k] = 1<<i
            self.used |= 1<<i

    def begin(self,code):
        # Do not pool values across different written invocations, even if
        # both happen to call the same entry.
        active = {k:bit for k,bit in self.positions.items() if k in code}
        if len(set(active.values()))!=len(active):
            raise Unsupported("ambiguous repeated entry slot")
        self.varies = any(bit & self.mask for bit in active.values())
        self.fixed = tuple(k for k,bit in active.items() if not bit & self.mask) if self.varies else ()
        self.groups = {}

    def observe(self,values,tag,states):
        if self.varies:
            # The transformation fixes the entire word effect. The tag
            # also fixes predicate results that projection kept separately.
            key = (tag,*(values[k] for k in self.fixed))
            self.groups[key] = self.groups.get(key,0) | states

    def finish(self,accept):
        self.influence.append(any(bool(ends & accept and ends & ~accept) for ends in self.groups.values()))
        self.counts.append(len(self.groups))

    def summary(self):
        return dict(usedMask=self.used,influence=self.influence,fixedCases=self.counts)
