"""Cross-syntax transport of the unchanged ink cards and supplied call layouts."""
from . import ink_shape_study as original, ink_collection_sources as collections
from . import ink_constructor_sources as builders, site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"ink_layout"
MODELS = original.MODELS
LANGS = dict(java="java",go="go",sql="sql",c="c",cpp="cpp",rs="rust")
KINDS = {"java":"method_invocation","sql":"invocation"}
RULES = {"call-"+ext:KINDS.get(ext,"call_expression") for ext in LANGS}
QUEUE = original.QUEUE
LAYOUTS = dict(java="java-collections",go="go-composite",sql="sqlite-json",
               c="counted",cpp="counted",rs="pairs")
BUILDERS = dict(object="record",array="series",integer="whole",string="text",boolean="flag",null="blank")


def tasks():
    rows = {}
    for deck in (original.values,original.fields):
        for split,cards in deck.cards().items():
            for title,model,label,bindings,expr in cards:
                for ext,lang in LANGS.items():
                    protocol = ext in ("c","cpp","rs")
                    renderer = builders if protocol else collections
                    src,a,b = renderer.render(ext,bindings,expr)
                    key = "-".join((lang,split,model,title))
                    options = dict(index=0,schema=original.SCHEMAS[model],layout=LAYOUTS[ext])
                    if protocol:
                        options["constructors"] = BUILDERS
                    rows[key] = dict(id=key,model=model,language=lang,file="Page."+ext,source=src,
                        start=a,end=b,fact="value_schema",options=options,expected=label,split=split,
                        group="protection" if label=="unknown" else "regular")
    _check(len(rows)==360,"changed denominator")
    return rows


def witness(c,f):
    return f["layout"]==c["options"]["layout"] and original.witness(c,f)


trial = site_trial.Trial(script=__file__,dependencies=(original,original.values,original.fields,collections,builders),
                         models=MODELS,rules=RULES,prefix="call",queue=QUEUE,tasks=tasks,witness=witness,root=ROOT)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
