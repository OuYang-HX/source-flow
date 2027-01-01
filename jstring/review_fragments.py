"""Optional, read-only context for exact matches in an otherwise invalid source.

Never replace a snapshot, site fact, vote or queue decision with a fragment.
"""
from bisect import bisect_left
from collections import OrderedDict
import re

from tree_sitter import Parser

from .engine import _line_data
from .inspection import Inspector
from .languages import grammar
from .observation_names import OBSERVATIONS

_FILES, _WINDOWS, _SITES = 16,64,128
_BYTES, _TOTAL = 65536,2*1024*1024
_NODES = 16384
_SPACE = bytes(i if i in (10,13) else 32 for i in range(256))
_TOKEN = re.compile(r"[a-zA-Z_][a-zA-Z_0-9-]{0,79}")


def _position(root,a,b):
    n = root.named_descendant_for_byte_range(a,b)
    if not n or n.byte_range!=(a,b) or n.is_extra or n.has_error or not _TOKEN.fullmatch(n.type):
        return None
    top = n
    for _ in range(128):
        if top.parent==root:
            return (n,top) if not top.has_error and not top.is_extra and _TOKEN.fullmatch(top.type) else None
        if not top.parent:
            break
        top = top.parent
    return None


def _windows(data,bad,top):
    # Try the maximal run of undamaged top-level siblings, then the owning
    # declaration alone. Keep trailing semicolons outside C++ class nodes.
    k = bisect_left(bad,(top.start_byte,-1))
    left = bad[k-1][1] if k else 0
    right = bad[k][0] if k<len(bad) else len(data)
    if not left<=top.start_byte<top.end_byte<=right:
        return
    yield left,right,"run"
    a,b = top.byte_range
    if data[b:b+1]==b";" and b<right:
        b += 1
    if (a,b)!=(left,right):
        yield a,b,"declaration"


def _signal(view,file,a,b,question,contract):
    if contract is None or len(question)!=1 or question[0] not in OBSERVATIONS:
        return None
    from .decisions import Request
    fact = question[0]
    decision = view.decide(Request(file,a,b,fact,contract))
    if decision.answer is None:
        return None
    f = decision.answer["facts"][fact]
    comparison = f.get("comparison")
    if (not f.get("complete") or f.get("status")!="solved" or f.get("reasons")
            or comparison not in ("present","absent")):
        return None
    info = dict(fact=fact,comparison=comparison)
    if fact=="class_hierarchy" and "diagnostic" in f:
        info["diagnostic"] = f["diagnostic"]
    return info


class Fragments:
    """One shared work budget per review, even for a plan with many rule groups."""
    def __init__(self):
        self.trees,self.views,self.signals = {},OrderedDict(),{}
        self.used = self.windows = self.sites = 0
        self.limited = False

    def _allow(self,bytes_,count,maximum):
        if count>=maximum or bytes_>_BYTES or self.used+bytes_>_TOTAL:
            self.limited = True
            return False
        self.used += bytes_
        return True

    def _tree(self,key,source,language):
        if key not in self.trees:
            if not self._allow(len(source),len(self.trees),_FILES):
                return None
            data = _line_data(source,language)
            tree = Parser(grammar(language)).parse(data)
            root = tree.root_node
            if root.descendant_count>_NODES:
                self.limited = True
                self.trees[key] = None
            else:
                bad = [c.byte_range for c in root.children if c.has_error or c.is_missing or c.is_error]
                self.trees[key] = (tree,data,bad) if root.has_error and bad else None
        return self.trees[key]

    def _view(self,key,raw,lang,lo,hi):
        window = key,lo,hi
        if window not in self.views:
            if not self._allow(len(raw),self.windows,_WINDOWS):
                return None
            self.windows += 1
            if len(self.views)>=8:
                self.views.popitem(last=False)
            masked = raw[:lo].translate(_SPACE)+raw[lo:hi]+raw[hi:].translate(_SPACE)
            self.views[window] = Inspector({key[1]:masked},languages={key[1]:lang})
        self.views.move_to_end(window)
        return self.views[window]

    def hint(self,key,source,side,question,contract):
        if not self._allow(0,self.sites,_SITES):
            return None
        self.sites += 1
        lang = side["language"]
        parsed = self._tree(key,source,lang)
        if parsed is None:
            return None
        tree,data,bad = parsed
        span = side["byteOffset"]
        a,b = span["start"],span["end"]
        where = _position(tree.root_node,a,b)
        if not where:
            return None
        selected,top = where
        match = side.get("matchByteOffset",span)
        if not top.start_byte<=match["start"]<=a<b<=match["end"]<=top.end_byte:
            return None
        file = key[1]
        best = None
        for lo,hi,strategy in _windows(data,bad,top):
            view = self._view(key,data,lang,lo,hi)
            root = view.evaluator.root_of(file) if view else None
            pair = _position(root,a,b) if root else None
            if not pair:
                continue
            node,owner = pair
            if node.type!=selected.type or owner.type!=top.type or owner.byte_range!=top.byte_range:
                continue
            result = dict(contextOnly=True,line=node.start_point.row+1,kind=node.type,
                          scope=dict(start=owner.start_byte,end=owner.end_byte,kind=owner.type),
                          window=dict(start=lo,end=hi,strategy=strategy))
            token = key,lo,hi,a,b,tuple(question),id(contract)
            if token not in self.signals:
                self.signals[token] = _signal(view,file,a,b,question,contract)
            signal = self.signals[token]
            if signal is not None:
                return dict(result,observation=signal.copy())
            if best is None:
                best = result
            if contract is None or len(question)!=1 or question[0] not in OBSERVATIONS:
                break
        return best

    def attach(self,report,before,after,question,contract):
        errors = {(e["side"],e["file"]) for e in report["sourceErrors"]
                  if e["reason"].endswith(" parse error")}
        if not errors:
            return
        count = shown = observations = 0
        for item in report["items"]:
            if not item["needsReview"]:
                continue
            file = item["file"]
            for key,sources in (("before",before),("after",after)):
                if key not in item or (key,file) not in errors:
                    continue
                count += 1
                side = item[key]
                result = self.hint((key,file),sources[file],side,question,contract)
                if result:
                    side["fragment"] = result
                    shown += 1
                    observations += int("observation" in result)
        if count:
            report["fragmentContext"] = dict(attempted=count,shown=shown,observations=observations,
                                             budgetLimited=self.limited)


def brief(hint):
    """Only export known structural fields and finite labels to compact pages."""
    if type(hint) is not dict or hint.get("contextOnly") is not True:
        return None
    scope,window = hint.get("scope"),hint.get("window")
    if (type(scope) is not dict or type(window) is not dict or type(hint.get("line")) is not int
            or any(type(v.get("kind")) is not str or not _TOKEN.fullmatch(v["kind"]) for v in (hint,scope))
            or any(type(v.get(k)) is not int for v in (scope,window) for k in ("start","end"))
            or not 0<=window["start"]<=scope["start"]<scope["end"]<=window["end"]<=_BYTES
            or window.get("strategy") not in ("run","declaration")):
        return None
    out = dict(contextOnly=True,line=hint["line"],kind=hint["kind"],
               scope={k:scope[k] for k in ("start","end","kind")},
               window={k:window[k] for k in ("start","end","strategy")})
    signal = hint.get("observation")
    if (type(signal) is dict and signal.get("fact") in OBSERVATIONS
            and signal.get("comparison") in ("present","absent")):
        out["observation"] = dict(fact=signal["fact"],comparison=signal["comparison"])
        if signal.get("diagnostic") in ("none","private","public-nonvirtual","protected-virtual"):
            out["observation"]["diagnostic"] = signal["diagnostic"]
    return out
