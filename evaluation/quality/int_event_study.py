"""Two grammar views of one fixed palette deck and six distinct arithmetic questions."""
from collections import Counter
import json
from . import int_event_cards as cards, site_trial
from .replay import _check, _json
from .scaling import HERE

ROOT = HERE/"results"/"int_event"
MODELS = {"wrap-add":128,"wrap-sub":191,"negative-to-unsigned":195,
          "unsigned-to-signed":196,"narrowing":197,"shift-count":1335}
PREVIOUS = {191:"pair",195:"fact",197:"pair"}
RULES = {"site-c":"call_expression","site-cpp":"call_expression"}
QUEUE = "argument-policy"


def tasks():
    rows,sources = {},set()
    for split,deck in cards.decks().items():
        labels = Counter()
        for event,name,helper,body,expr,expected in deck:
            _check(event in MODELS and (type(expected) is bool or expected is None),"invalid integer question")
            labels[event,expected] += 1
            head = f"// 配色\n{helper}\nvoid draw() {{\n    {body}\n    "
            site = f"show({expr})"
            src = head+site+";\n}\n"
            _check(src not in sources,"duplicate example or split leak")
            sources.add(src)
            for lang in ("c","cpp"):
                key = lang+"-"+name
                _check(key not in rows,"duplicate arithmetic card")
                rows[key] = dict(id=key,file="Pad."+lang,source=src,language=lang,
                    start=len(head.encode()),end=len((head+site).encode()),split=split,
                    fact="argument_policy",model=event,
                    options=dict(model="integer-event",abi="c8-s16-i32",index=0,event=event),
                    expected="unknown" if expected is None else "present" if expected else "absent",
                    group="protection" if expected is None else "regular")
        _check(labels==Counter({(m,b):n for m in MODELS for b,n in [(True,2),(False,2),(None,1)]}),
               "changed labels")
    _check(len(rows)==120,"changed arithmetic panel")
    return rows


def witness(c,f):
    if not (f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"])
            and all(f[k]==v for k,v in c["options"].items())):
        return False
    steps,found = f["steps"],[]
    needed = set()
    for i,step in enumerate(steps):
        refs,op,kind,band = (step[k] for k in ("sources","op","type","band"))
        if any(r<0 or r>=i for r in refs):
            return False
        needed.update(refs)
        event = c["model"]
        if op=="convert":
            old = steps[refs[0]]["type"]
            matched = ((event=="negative-to-unsigned" and kind[0]=="u" and band=="below") or
                       (event=="unsigned-to-signed" and kind[0]=="i" and old[0]=="u" and band=="above") or
                       (event=="narrowing" and int(old[1:])>int(kind[1:]) and band!="within"))
        else:
            matched = ((event=="shift-count" and op in ("<<",">>") and band!="within") or
                       (event=="wrap-add" and op=="+" and kind=="u32" and band=="above") or
                       (event=="wrap-sub" and op=="-" and kind=="u32" and band=="below"))
        if matched:
            found.append(i)
    return (steps and needed==set(range(len(steps)-1)) and found==f["occurrences"]
            and bool(found)==(c["expected"]=="present"))


class Trial(site_trial.Trial):
    def layer(self,scores):
        return _json([dict(r,previous=PREVIOUS.get(r["cwe"],"open"))
                      for r in json.loads(super().layer(scores))])


trial = Trial(script=__file__,dependencies=(cards,),models=MODELS,rules=RULES,prefix="site",
              queue=QUEUE,tasks=tasks,witness=witness,root=ROOT)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
