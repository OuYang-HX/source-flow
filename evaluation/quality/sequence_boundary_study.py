"""Conditional marker presence and agreement with an explicit sequence count."""
from collections import Counter
from . import edge_canvas, palette_cases, site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"sequence_boundary"
MODELS = dict(terminated=170,counted=626)
LANGS = dict(**palette_cases.EXT,sql="sql")
KINDS = dict(java="array_access",go="index_expression",rust="index_expression",
             python="subscript",sql="select")
RULES = {"site-"+ext:KINDS.get(lang,"subscript_expression") for lang,ext in LANGS.items()}


def render(lang,values,held,guard):
    if lang=="sql":
        words = list(map(str,values))
        if guard:
            words[1] += " + 0"
        source = "SELECT "+", ".join(words)
        return source+";",0,len(source)
    mode = "value" if lang=="rust" or lang=="go" and held else "shared"
    pos = len(values)-1 if held else 1
    edited = list(values)
    edited[pos] = 0 if values[pos] else 10
    initial,end = (tuple(edited),values) if mode=="shared" else (values,edited)
    edits = [("a",initial),("b","a")]
    target = "b"
    if held:
        edits.append(("c","b"))
        target = "c"
    edits.append(((target,pos),end[pos]))
    read = ("a",0)
    _check(palette_cases.model(edits,read,mode)["final"]==list(values),"different storage interpretation")
    return palette_cases.render(lang,mode,edits,read,2 if guard else 0)


def tasks():
    rows = {}
    for model in MODELS:
        options = dict(model=model,marker=0,start=1)
        if model=="counted":
            options["countIndex"] = 0
        for split,items in edge_canvas.cards(model).items():
            counts = Counter()
            for name,values,issue in items:
                first = next((i for i,v in enumerate(values[1:]) if v==0),None)
                problem = first is None or model=="counted" and values[0]!=first
                _check(issue is None or issue is problem,"different marker interpretation")
                expected = "unknown" if issue is None else "present" if issue else "absent"
                counts[expected] += 1
                for lang,ext in LANGS.items():
                    source,start,end = render(lang,values,split=="heldout",issue is None)
                    key = "-".join((model,split,name,lang))
                    rows[key] = dict(id=key,file="Panel."+ext,language=lang,source=source,start=start,end=end,
                        split=split,model=model,options=options,fact="sequence_boundary",expected=expected,
                        first=first,extent=len(values)-1,declared=values[0] if model=="counted" else None,
                        group="regular" if issue is not None else "protection")
            _check(counts==dict(present=4,absent=4,unknown=2),"different group sizes")
    _check(len(rows)==len({(c["language"],c["source"]) for c in rows.values()})==440,"repeated input")
    return rows


def witness(c,f):
    return (f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"])
            and all(f[k]==c[k] for k in ("first","extent","declared","model")))


trial = site_trial.Trial(script=__file__,dependencies=(edge_canvas,palette_cases),models=MODELS,rules=RULES,
               prefix="site",queue="sequence-boundary",tasks=tasks,witness=witness,root=ROOT,
               include=lambda r:r["language"] in ("c","cpp"))
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
