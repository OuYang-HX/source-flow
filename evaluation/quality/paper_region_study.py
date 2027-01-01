"""Two independent questions about where the selected strip ends."""
from . import paper_region_cards as deck, site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"paper_region"
MODELS = {"automatic":562,"element":466}
RULES = {"return-c":"return_statement","return-cpp":"return_statement"}
QUEUE = "return-region"


def render(objects,bindings,expr):
    lines = ["int *step(int *p, int n) { return p + n; }", "int *draw(int x, int y) {"]
    for name,storage,extent in objects:
        _check(storage in ("local","static") and 1<=extent<=8, "unknown strip")
        lines.append(("    static " if storage=="static" else "    ")+f"int {name}[{extent}];")
    for name,value in bindings:
        lines.append(f"    int *{name} = {value};")
    ret = "return "+expr+";"
    lines.extend(("    "+ret,"}"))
    source = "\n".join(lines)+"\n"
    start = source.index(ret)
    return source,start,start+len(ret)


def tasks():
    rows = {}
    for split,cards in deck.cards().items():
        for title,model,label,objects,bindings,expr in cards:
            _check(model in MODELS and (label=="?" or len(label)==4 and set(label)<={"0","1"}), "bad label")
            src,a,b = render(objects,bindings,expr)
            for lang in ("c","cpp"):
                k = "-".join((lang,split,title))
                rows[k] = dict(id=k,model=model,language=lang,file="Paper."+lang,source=src,
                         start=a,end=b,fact="return_region",labels=label,
                         options=dict(model=model,minParameter=0,maxParameter=1),
                         expected="unknown" if label=="?" else "present" if "1" in label else "absent",
                         split=split,group="protection" if label=="?" else "regular")
    _check(len(rows)==len({(r["language"],r["source"]) for r in rows.values()})==48, "duplicate drawing")
    return rows


def witness(c,f):
    return (f["model"]==c["model"] and f["inputs"]==4 and len(f["positions"])==4
            and f["matching"]==[i for i,v in enumerate(c["labels"]) if v=="1"]
            and f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"]))


trial = site_trial.Trial(script=__file__,dependencies=(deck,),models=MODELS,rules=RULES,prefix="return",
                         queue=QUEUE,tasks=tasks,witness=witness,root=ROOT)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
