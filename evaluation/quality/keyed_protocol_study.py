"""Treat a board number as an identity. Exhaust all small concrete assignments."""
from collections import Counter
from itertools import product

from . import key_check_cards,key_stage_cards,helper_local_cases as syntax,site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"keyed_protocol"
MODELS = dict(check=414,stage=None)
QUEUE = "handle-observations"
LANGS = syntax._EXTENSIONS
RULES = {"site-"+ext:{"python":"call","java":"method_invocation"}.get(lang,"call_expression")
         for lang,ext in LANGS.items()}
SPECS = {"check":("mark",2,{"verify":[1,1],"revoke":[0,0]},{"certify":"verify","cancel":"revoke"}),
         "stage":("draw",4,{"begin":[1,1,1],"finish":[0,2,0]},{"prepare":"begin","complete":"finish"})}


def oracle(program,key,mode):
    _,allowed,_,helpers = SPECS[mode]
    states = [0]*4
    for x,y in product(range(7),repeat=2):
        board = [0]*7
        values = {"x":x,"y":y,**{str(i):i for i in range(5)}}
        def execute(items):
            for step in items:
                if type(step) is tuple:
                    cond,yes,no = step
                    if execute(yes if bool(values[cond[0]])==bool(int(cond[1])) else no):
                        return True
                elif step=="return":
                    return True
                else:
                    name,letter = step.split()
                    name = helpers.get(name,name)
                    i = values[letter]
                    if name=="fog":
                        raise LookupError
                    if name in ("verify","begin"):
                        board[i] = 1
                    elif name=="revoke":
                        board[i] = 0
                    elif name=="finish":
                        board[i] = 2 if board[i]==1 else 0
                    else:
                        raise ValueError(name)
            return False
        try:
            if not execute(program):
                states[2*bool(x)+bool(y)] |= 1<<board[values[key]]
        except LookupError:
            return "?",[]
    return "".join("1" if s & ~allowed else "0" for s in states),states


def render(lang,steps,selected,mode):
    use,_,_,aliases = SPECS[mode]
    py,java = lang=="python",lang=="java"
    suffix = "" if py or lang=="go" else ";"
    indent = "    " if java else ""
    lines = [("#" if py else "//")+" 教室画板"]
    if java:
        lines.append("class Sketch {")
    elif lang=="go":
        lines.append("package sketch")

    def body(items,pad):
        if not items and py:
            lines.append(pad+"pass")
        for step in items:
            if type(step) is tuple:
                cond,yes,no = step
                op = "==" if cond[1]=="0" else "!="
                if lang in {"javascript","typescript","tsx","arkts"}:
                    op += "="
                test = f"{cond[0]} {op} 0"
                if lang not in ("python","go","rust"):
                    test = "("+test+")"
                lines.append(pad+"if "+test+(":" if py else " {"))
                body(yes,pad+"    ")
                if no:
                    lines.append(pad+("else:" if py else "} else {"))
                    body(no,pad+"    ")
                if not py:
                    lines.append(pad+"}")
            elif step=="return":
                lines.append(pad+step+suffix)
            else:
                name,arg = step.split()
                lines.append(pad+name+"("+arg+")"+suffix)
    def procedure(name,args,items):
        lines.append(indent+syntax._header(lang,name,args,False))
        body(items,indent+"    ")
        if not py:
            lines.append(indent+"}")
        lines.append("")
    for name,target in aliases.items():
        procedure(name,"k",[target+" k"])
    procedure("paint","x y",[*steps,use+" "+selected])
    if java:
        lines.append("}")
    source = "\n".join(lines)+"\n"
    point = f"{use}({selected})".encode()
    start = source.encode().rindex(point)
    return source,start,start+len(point)


def tasks():
    rows = {}
    for mode,deck in (("check",key_check_cards),("stage",key_stage_cards)):
        use,allowed,table,_ = SPECS[mode]
        options = dict(model="keyed",branches="zero-tests",use=use,allowed=allowed,transitions=table)
        for split,cards in deck.cards().items():
            counts = Counter()
            for name,steps,selected,trace in cards:
                actual,states = oracle(steps,selected,mode)
                _check(actual==trace,"different board "+name+" "+actual)
                expected = "unknown" if trace=="?" else "present" if "1" in trace else "absent"
                counts[expected] += 1
                for lang,ext in LANGS.items():
                    s,a,b = render(lang,steps,selected,mode)
                    key = "-".join((lang,mode,split,name))
                    rows[key] = dict(id=key,file="Sketch."+ext,source=s,language=lang,start=a,end=b,split=split,
                        fact="handle_state",options=options,trace=trace,states=states,model=mode,expected=expected,
                        group="protection" if trace=="?" else "regular")
            _check(counts==dict(present=4,absent=4,unknown=2),"changed key balance")
    _check(len(rows)==len({(r["language"],r["source"]) for r in rows.values()})==400,"duplicate board")
    return rows


def witness(c,f):
    return (f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"]) and f["inputs"]==4
            and f["matching"]==[i for i,v in enumerate(c["trace"]) if v=="1"]
            and f["stateMasks"]==c["states"] and f["model"]=="keyed")


trial = site_trial.Trial(script=__file__,dependencies=(key_check_cards,key_stage_cards,syntax),
            models=MODELS,rules=RULES,prefix="site",queue=QUEUE,tasks=tasks,
            witness=witness,root=ROOT,include=lambda row:row["cwe"]==414)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
