"""Hand-traced key selection on the object that reaches a drawing call."""
from . import key_write_study as base, native_key_sources as source, site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"native_key"
MODELS,QUEUE = base.MODELS,base.QUEUE
LANGS = {"c":"c","cpp":"cpp","rust":"rs"}
RULES = {"site-"+ext:"call_expression" for ext in LANGS.values()}


def options(role):
    return dict(base.options(role),handles=dict(create="fresh",write="stamp"))


def tasks():
    rows,seen = {},set()
    for model,deck in (("slot",base.slots),("batch",base.board)):
        call = {"slot":b"showSlot(x)","batch":b"showBoard(x)"}[model]
        for split,cards in deck.cards().items():
            for name,steps,label in cards:
                proof = None if label is None else base.oracle(steps,model)
                _check(label is None or bool(proof["pairs"]) is label,"inconsistent label "+name)
                for lang,ext in LANGS.items():
                    s,a,b = source.render(lang,steps,model)
                    _check((lang,s) not in seen and s.encode()[a:b]==call,"duplicate or shifted input")
                    seen.add((lang,s))
                    key = lang+"-"+model+"-"+name
                    rows[key] = dict(id=key,file="Sketch."+ext,source=s,language=lang,start=a,end=b,split=split,
                        fact="object_contract",options=options(model),model=model,proof=proof,
                        expected="unknown" if label is None else "present" if label else "absent",
                        group="protection" if label is None else "regular")
    _check(len(rows)==144,"changed panel")
    return rows


def witness(c,f):
    return f["storage"]=="handles" and base.witness(c,f)


trial = site_trial.Trial(script=__file__,dependencies=(base,base.slots,base.board,source),models=MODELS,
            rules=RULES,prefix="site",queue=QUEUE,tasks=tasks,witness=witness,root=ROOT)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
