"""Per-invocation provenance at a labelled drawing call. No target is executed."""
from collections import Counter

from . import (badge_route_cards, kite_route_cards, paper_route_cards,
               call_observations as calls, helper_local_cases as syntax, site_trial)
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"routed_text"
DECKS = (paper_route_cards,kite_route_cards,badge_route_cards)
MODELS = {name:spec[0] for deck in DECKS for name,spec in deck.DECK.items()}
QUEUE = "argument-transfer"
RULES = calls.RULES


def reference(table,filters,mask):
    """Read one row at a time with plain string operators, independent of Source Flow."""
    operators = dict(eq=str.__eq__,contains=str.__contains__,starts=str.startswith,ends=str.endswith)
    if any("?" in row for row in table):
        return "?",[],[]
    accepted,sources,answers = [],[],[]
    for row in table:
        _check(len(row)==4 and all(row[i] not in ("x","y") for i,_,_ in filters),"nonliteral key")
        use = all(operators[op](row[i],word) for i,op,word in filters)
        roles = [{"x":1,"y":2}.get(p,0) for p in row]
        accepted.append(use)
        sources.append(roles)
        answers.append("1" if use and any(v==1 and mask>>i&1 for i,v in enumerate(roles)) else "0")
    return "".join(answers),accepted,sources


def render(lang,table,held):
    py = lang=="python"
    eol = "" if py or lang=="go" else ";"
    rows = {"go":["package sketch"],"java":["class Sketch {"]}.get(lang,[])

    def procedure(name,params,body,returns=False):
        native = {"java":"String {}","python":"{}: str","go":"{} string","javascript":"{}",
                  "c":"const char *{}","cpp":"const char *{}","rust":"{}: &str"}.get(lang,"{}: string")
        result = {"java":"String ","python":" -> str","go":" string","javascript":"",
                  "rust":" -> &str","c":"const char *","cpp":"const char *"}.get(lang,": string")
        if not returns:
            result = {"java":"void ","python":" -> None","go":"","javascript":"","rust":"",
                      "c":"void ","cpp":"void "}.get(lang,": void")
        prefix = {"go":"func ","rust":"fn ","python":"def ","java":"static ","c":"","cpp":""}.get(lang,"function ")
        left = lang in ("java","c","cpp")
        head = name+"("+", ".join(native.format(p) for p in params)+")"
        rows.append(prefix+(result+head if left else head+result)+(":" if py else " {"))
        rows.extend("    "+line+eol for line in body)
        if not py:
            rows.append("}")

    def piece(p):
        if p in ("x","y"):
            return "carry("+p+")" if held else p
        return "missing(x)" if p=="?" else '"'+p+'"'

    call = "draw(a, b, c, d)"
    procedure("draw","abcd",["pass"] if py else [])
    if held:
        procedure("carry","w",["return w"],True)
    procedure("place","abcd",[call])
    procedure("paint","xy",["place("+", ".join(map(piece,row))+")" for row in table])
    if lang=="java":
        rows.append("}")
    source = "\n".join(rows)+"\n"
    start = source.encode().rindex(call.encode())
    return source,start,start+len(call.encode())


def tasks():
    rows,seen = {},set()
    for deck in DECKS:
        for name,(_,filters,mask,groups) in deck.DECK.items():
            options = dict(entry="paint",inputMask=1,outputMask=mask,
                           where=[dict(argument=k,op=op,value=v) for k,op,v in filters])
            for split,group in groups.items():
                balance = Counter()
                for title,expected,table in group:
                    _check(table not in seen and len(set(table))==len(table),"repeated drawing")
                    seen.add(table)
                    bits,admitted,origins = reference(table,filters,mask)
                    _check(bits==expected,"hand trace differs from independent rows")
                    label = "unknown" if bits=="?" else "present" if "1" in bits else "absent"
                    balance[label] += 1
                    for lang,ext in syntax._EXTENSIONS.items():
                        source,a,b = render(lang,table,split=="heldout")
                        k = "-".join((name,lang,split,title.replace(" ","-")))
                        rows[k] = dict(id=k,model=name,language=lang,split=split,file="Sketch."+ext,
                                 source=source,start=a,end=b,labels=bits,origins=origins,admitted=admitted,
                                 fact="argument_transfer",options=options,expected=label,
                                 group="protection" if bits=="?" else "regular")
                _check(balance==dict(present=2,absent=2,unknown=2),"changed balance")
    _check(len(rows)==len({(c["language"],c["source"]) for c in rows.values()})==720,"duplicate selection")
    return rows


def _witness(c,f):
    return (f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"])
            and f["inputMask"]==1 and f["outputMask"]==c["options"]["outputMask"]
            and f["callerCases"]==len(c["labels"]) and f["origins"]==c["origins"]
            and f["admitted"]==c["admitted"] and f["transferred"]==[bit=="1" for bit in c["labels"]])


trial = site_trial.Trial(script=__file__,dependencies=(*DECKS,syntax,calls,calls.operands_probe),
                         models=MODELS,rules=RULES,prefix="call",queue=QUEUE,tasks=tasks,
                         witness=_witness,root=ROOT)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
