"""Hand-labelled ribbon questions over arbitrary-length open text inputs."""
from collections import Counter
from itertools import product

from . import call_observations as calls, helper_local_cases as syntax, open_frame_cards, open_panel_cards, site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"open_words"
MODELS = {"field":116, "breaks":93, "toggle":138, "ending":159}
QUEUE = "argument-language"
# Input alphabet, distinguished symbols, accepting states, transition table.
SPECS = {
    "field": ("|a", "`|", "001", [[1,2,0],[0,1,1],[2,2,2]]),
    "breaks": ("\r\na", "`\r\n", "0001", [[1,2,0,0],[0,1,1,1],[1,2,3,0],[3,3,3,3]]),
    "toggle": ("~a","~","01",[[1,0],[0,1]]),
    "ending": ("~a","~","01",[[1,0],[0,0]])
}


def _observe(model,text):
    if model=="toggle":
        return text.count("~")%2==1
    if model=="ending":
        return (len(text)-len(text.rstrip("~")))%2==1
    regions = text.split("`")
    _check(len(regions)%2==1,"unbalanced frame")
    return any(("|" if model=="field" else "\r\n") in region for region in regions[::2])


def _examples(model,pieces,expected):
    letters = SPECS[model][0]
    short = ["".join(word) for n in range(4) for word in product(letters,repeat=n)]
    outcomes = set()
    for x,y in product(short,repeat=2):
        text = "".join(x if part=="x" else y if part=="y" else part for part in pieces)
        outcomes.add(_observe(model,text))
    _check(outcomes==({False,True} if expected=="mixed" else {False}),"short word contradicts label")


def _render(lang,held,pieces):
    rust,py,go = lang=="rust",lang=="python",lang=="go"
    suffix = "" if py or go else ";"
    rows = {"java":["class Sketch {"],"go":["package sketch"]}.get(lang,[])

    def procedure(name,params,statement="",returns=False):
        args = []
        for p in params:
            args.append({"python":p+": str","java":"String "+p,"javascript":p,"go":p+" string",
                         "c":"const char *"+p,"cpp":"const char *"+p,"rust":p+": &str"}.get(lang,p+": string"))
        head = name+"("+", ".join(args)+")"
        if py:
            rows.append("def "+head+(" -> str:" if returns else " -> None:"))
        elif lang=="java":
            rows.append("static "+("String " if returns else "void ")+head+" {")
        elif go:
            rows.append("func "+head+(" string" if returns else "")+" {")
        elif lang in ("c","cpp"):
            rows.append(("const char *" if returns else "void ")+head+" {")
        elif rust:
            rows.append("fn "+head+(" -> &str" if returns else "")+" {")
        else:
            result = "" if lang=="javascript" else ": string" if returns else ": void"
            rows.append("function "+head+result+" {")
        if statement:
            rows.append("    "+statement+suffix)
        elif py:
            rows.append("    pass")
        if not py:
            rows.append("}")

    procedure("draw","abcdef"[:len(pieces)])
    if held:
        procedure("carry","s","return s",True)
    def piece(p):
        if p in ("x","y"):
            return "carry("+p+")" if held else p
        return {"?":"missing(x)","!":"shade(y)"}.get(p,'"'+p+'"')
    call = "draw("+", ".join(map(piece,pieces))+")"
    procedure("paint","xy",call)
    if lang=="java":
        rows.append("}")
    source = "\n".join(rows)+"\n"
    start = source.encode().rindex(call.encode())
    return source,start,start+len(call.encode())


def tasks():
    groups = open_frame_cards.cards() | open_panel_cards.cards()
    _check(set(groups)=={(m,s) for m in MODELS for s in ("calibration","heldout")},"different groups")
    rows,seen = {},set()
    for (model,split),cards in groups.items():
        letters,alphabet,accepting,table = SPECS[model]
        options = dict(model="dfa",selection="sequence",question="possible",letters=letters,
                       alphabet=alphabet,accepting=accepting,initial=0,transitions=table)
        _check(Counter(t[1] for t in cards)==dict(mixed=2,never=2,unknown=2),"changed balance")
        for title,label,pieces in cards:
            guard = label=="unknown"
            _check(guard==bool(set(pieces)&{"?","!"}) and 1<=len(pieces)<=6,"incorrect guard")
            if not guard:
                _examples(model,pieces,label)
            seen.add(pieces)
            for lang,ext in syntax._EXTENSIONS.items():
                src,a,b = _render(lang,split=="heldout",pieces)
                key = "-".join((lang,model,split,title))
                rows[key] = dict(id=key,language=lang,model=model,split=split,file="Sketch."+ext,
                                 source=src,start=a,end=b,fact="argument_language",options=options,
                                 expected={"mixed":"present","never":"absent","unknown":"unknown"}[label],
                                 group="protection" if guard else "regular",outcome=label,pieces=list(pieces))
    _check(len(seen)==48 and len(rows)==len({(v["language"],v["source"]) for v in rows.values()})==480,
           "duplicate drawings")
    return rows


def _witness(c,f):
    return (f["outcomes"]==[c["outcome"]] and f["callerCases"]==1
            and len(f["roots"])==len(c["pieces"]) and f["question"]=="possible"
            and f["openParameters"]==len(set(c["pieces"]) & {"x","y"})
            and f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"])
            and any(n["kind"]=="parameter" for n in f["nodes"]))


trial = site_trial.Trial(script=__file__, dependencies=(open_panel_cards,open_frame_cards,calls,syntax,calls.operands_probe),
                         models=MODELS,rules=calls.RULES,prefix="call",queue=QUEUE,tasks=tasks,
                         witness=_witness,root=ROOT)
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__=="__main__":
    trial.main()
