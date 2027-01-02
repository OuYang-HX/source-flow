"""PR comparisons of linked text observations under the same open inputs."""
from .decision_errors import Exhausted,Unsupported
from .range_program import need
from .review_text import _unknown
from .shape_schema import digest
from .text_targets import target_key
from .word_bridge import Alphabet,pair
from .word_effects import _limit
from .word_pair import compare


def validate(contract):
    if (not contract or contract.get("joins")!="paths" or contract.get("receiver")!="qualified"
            or contract.get("inputs")!="open" or contract.get("conditions")!="linked"):
        raise ValueError("paired text paths require open inputs, linked conditions, joined paths and a qualified receiver")


def _tag(a,b,delta):
    return digest([a["linkTag"],b["linkTag"],{k:v for k,v in delta.items() if k!="pairTag"}])


class Alignment:
    linked_paths = True

    def __init__(self,mode,contract):
        if mode!="paired":
            raise ValueError("linked text changes require paired records")
        validate(contract)
        self.tables,self.ids = {},{}
        self.budget = 1<<23

    def record(self,f,options,spelling,names,lang):
        if len(self.tables)>=4096 or len(self.ids)>65536:
            return
        alphabet = Alphabet(f,options,spelling,names,lang,lambda c:self.ids.setdefault(c,len(self.ids)))
        self.tables[id(f)] = f,alphabet

    def finish(self):
        self.ids.clear()

    def spend(self,n):
        self.budget -= n
        _limit(self.budget>=0)

    def compare(self,a,b,errors,before,after):
        if errors or a is None or b is None or a.language!=b.language:
            return _unknown("expected a unique pair in the same language")
        left,right = a.facts["argument_language"],b.facts["argument_language"]
        if not all(f.get("complete") for f in (left,right)):
            limited = any(f.get("status")=="exhausted" for f in (left,right))
            return _unknown("incomplete text paths","exhausted" if limited else "unsupported")
        if id(left) not in self.tables or id(right) not in self.tables:
            return _unknown("paired text input budget exceeded","exhausted")
        try:
            need(target_key(left)==target_key(right) and left["policy"]==right["policy"],
                 "changed observation target or contract")
            bridge = pair(self.tables[id(left)][1],self.tables[id(right)][1])
            result = compare(left,right,bridge,self.spend)
            result["bridge"] = bridge
            result["pairTag"] = _tag(left,right,result)
            return result
        except (Exhausted,Unsupported) as exc:
            return _unknown(str(exc),exc.reason.value)


def brief(delta):
    from .text_routes import _sites
    names = ("rows","beforeCases","afterCases","addedPaths","removedPaths","changed","same",
             "arrived","departed","excluded")
    try:
        need(type(delta) is dict and delta["alignment"]=="linked-paths"
             and delta["status"]=="solved" and delta["complete"] is True
             and all(type(delta[k]) is int and 0<=delta[k]<=4096 for k in names))
        counts = {k:delta[k] for k in names}
        need(sum(counts[k] for k in names[-5:])==counts["rows"])
        shared = counts["afterCases"]-counts["addedPaths"]
        need(0<=shared==counts["beforeCases"]-counts["removedPaths"] and shared<=counts["rows"]
             and 0<counts["beforeCases"]<=64 and 0<counts["afterCases"]<=64)
        first = delta["first"]
        change = any(counts[k] for k in ("addedPaths","removedPaths","changed","arrived","departed"))
        if change:
            kind = first["change"]
            need(delta["comparison"]=="changed" and kind in ("changed","arrived","departed","addedPaths","removedPaths")
                 and counts[kind]>0 and (first["before"] is None)==(kind=="addedPaths")
                 and (first["after"] is None)==(kind=="removedPaths"))
            first = dict(change=kind,before=_sites(first["before"]),after=_sites(first["after"]))
        else:
            need(first is None and delta["comparison"]=="equal")
        return dict(comparison=delta["comparison"],alignment="linked-paths",first=first,**counts)
    except (ValueError,KeyError,IndexError,TypeError,AttributeError,RecursionError):
        return dict(comparison="unknown")


def equal(item):
    """Only a replayed equality can defer a changed or unresolved item."""
    from .argument_language import check
    from .review_questions import _retain
    from .word_lengths import NOTE as length
    from .word_templates import NOTE as template

    def verify(f,side,path):
        need(f["joins"]=="paths" and f["inputs"]=="open" and f["receiver"]=="qualified")
        return check(f,side,path,paired=True)

    def assumptions(f):
        # These annotations document checked syntax that may have changed.
        # Both validators independently reconstruct each representation.
        return [a for a in f["assumptions"] if a not in (length,template)]

    budget = 1<<23
    def spend(n):
        nonlocal budget
        budget -= n
        _limit(budget>=0)
    try:
        d = item["textDelta"]
        need(item["status"] in ("changed","unresolved") and brief(d)["comparison"]=="equal")
        need(_retain(item,"argument_language",verify,assumptions=assumptions) is None)
        left,right = (item[k]["facts"]["argument_language"] for k in ("before","after"))
        need(d["pairTag"]==_tag(left,right,d))
        replay = compare(left,right,d["bridge"],spend)
        return replay["comparison"]=="equal" and digest(replay)==digest(
            {k:v for k,v in d.items() if k not in ("pairTag","bridge")})
    except (ValueError,KeyError,IndexError,TypeError,AttributeError,RecursionError):
        return False
