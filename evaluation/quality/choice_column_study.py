"""The frozen coordinate tasks as single-relation SQL projections."""
from . import choice_column_sources as source, dial_choice_study as base, site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"choice_column"
MODELS,QUEUE = base.MODELS,base.QUEUE
RULES = {"site-sql":"statement"}


def tasks():
    rows,seen = {},set()
    for model,deck,options in (("setting",base.dials,base.SETTING),("resource",base.atlas,base.RESOURCE)):
        options = dict(options,selection="columns",entry="src")
        for split,cards in deck.cards().items():
            for name,steps,label in cards:
                s,a,b = source.render(steps,model)
                _check(s not in seen and s.encode()[a:b].startswith((b"SELECT ",b"WITH "))
                       and s.encode()[b:b+1]==b";","duplicate or shifted SQL source")
                seen.add(s)
                key = "sql-"+model+"-"+name
                proof = None if label is None else base.oracle(steps,model=="setting")
                _check(label is None or bool(proof["escapes"]) is label,"hand label mismatch")
                rows[key] = dict(id=key,file="Sketch.sql",source=s,language="sql",start=a,end=b,split=split,
                    fact="argument_policy",options=options,proof=proof,model=model,
                    expected="unknown" if label is None else "present" if label else "absent",
                    group="protection" if label is None else "regular")
    _check(len(rows)==48,"changed projected inputs")
    return rows


def witness(c,f):
    return f["selection"]=="columns" and base.witness(c,f)


trial = site_trial.Trial(script=__file__,dependencies=(source,base,base.dials,base.atlas),models=MODELS,
            rules=RULES,prefix="site",queue=QUEUE,tasks=tasks,witness=witness,root=ROOT)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
