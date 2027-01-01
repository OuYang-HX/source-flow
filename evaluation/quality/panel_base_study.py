"""Check a supplied parent and only the selected class's own field declarations."""
from . import panel_base_cards as deck, site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"panel_base"
MODELS = dict(ancestry=104,privateFields=608)
QUEUE = "class-hierarchy"
RULES = {"type-java":"class_declaration"}


def tasks():
    rows,seen = {},set()
    for split,cards in deck.cards().items():
        for name,model,label,prefix,selected,suffix in cards:
            src = prefix+selected+suffix
            _check(model in MODELS and label in ("present","absent","unknown") and name not in rows
                   and src not in seen and src.count(selected)==1,"duplicate or invalid selection")
            seen.add(src)
            rows[name] = dict(id=name,model=model,language="java",file="Page.java",source=src,
                  start=len(prefix.encode()),end=len((prefix+selected).encode()),fact="class_hierarchy",
                  options=dict(model=model,base="PanelBase"),expected=label,split=split,
                  group="protection" if label=="unknown" else "regular")
    _check(len(rows)==32,"changed denominator")
    return rows


def witness(c,f):
    chain = f["chain"]
    if (not chain or chain[0]["site"]!=f["site"] or len(chain)!=f["depth"]+1
            or f["site"]["byteOffset"]!=dict(start=c["start"],end=c["end"])):
        return False
    if c["model"]=="ancestry":
        return f["derived"]==(c["expected"]=="absent")
    return f["derived"] and bool(f["exposed"])==(c["expected"]=="present")


trial = site_trial.Trial(script=__file__,dependencies=(deck,),models=MODELS,rules=RULES,prefix="type",
                         queue=QUEUE,tasks=tasks,witness=witness,root=ROOT)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
