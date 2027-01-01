"""Counterfactual value influence over small, declared coordinate domains."""
import ast
from itertools import combinations, product
import operator

from . import dial_choice_cards as dials, atlas_choice_cards as atlas, dial_choice_sources as source
from . import helper_local_cases, site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"dial_choice"
MODELS = dict(setting=15,resource=99)
LANGS = helper_local_cases._EXTENSIONS
RULES = {"site-"+ext:{"python":"call","java":"method_invocation"}.get(lang,"call_expression")
         for lang,ext in LANGS.items()}
DOMAIN = [[0,1,2],[0,1],[0,1]]
SETTING = dict(model="finite-choices",domains=DOMAIN,inputMask=1,outputMask=1)
RESOURCE = dict(model="finite-choices",domains=DOMAIN,inputMask=3,outputMask=3,allowedTuples=[[0,1],[1,0],[2,2]])
QUEUE = "argument-policy"


def sample(steps,u,p,q):
    # Read the tiny card notation only. Never load or execute a source example.
    values = dict(x=0,y=1,u=u,p=p,q=q)
    ops = {ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul}
    helpers = {"pool":operator.add,"cancel":lambda a:0,"pick":lambda a,b:a or b,"mirror":lambda a:a}
    def read(expr):
        if isinstance(expr,ast.Name):
            return values[expr.id]
        if isinstance(expr,ast.Constant):
            _check(type(expr.value) is int,"expected integer")
            return expr.value
        if isinstance(expr,ast.BinOp):
            return ops[type(expr.op)](read(expr.left),read(expr.right))
        _check(isinstance(expr,ast.Call) and not expr.keywords,"expected positional operation")
        return helpers[expr.func.id](*(read(a) for a in expr.args))

    def walk(rows):
        for row in rows:
            if row=="observe":
                return values["x"],values["y"]
            if row=="return":
                return ()
            if type(row) is tuple:
                test,yes,no = row
                outcome = walk(yes if bool(values[test[0]])==bool(int(test[1])) else no)
                if outcome is not None:
                    return outcome
            else:
                name,text = row.split("=")
                values[name] = read(ast.parse(text.strip(),mode="eval").body)
        return None
    return walk(steps)


def oracle(steps,setting):
    inputs = list(product(*DOMAIN))
    values = [sample(steps,*r) for r in inputs]
    values = [v[:1 if setting else 2] if v else None for v in values]
    ids = {}
    groups = [None if v is None else ids.setdefault(v,len(ids)) for v in values]
    allowed = [] if setting else [i for v,i in ids.items() if v in ((0,1),(1,0),(2,2))]
    changes,escapes,reach = [],[],[]
    for a,b in combinations(range(len(inputs)),2):
        fixed = 1 if setting else 2
        if inputs[a][fixed:]!=inputs[b][fixed:] or groups[a]==groups[b]:
            continue
        if None in (groups[a],groups[b]):
            reach.append([a,b])
        else:
            changes.append([a,b])
            if groups[a] not in allowed or groups[b] not in allowed:
                escapes.append([a,b])
    _check(ids,"unreachable observation")
    return dict(classes=groups,admitted=allowed,changes=changes,escapes=escapes,reach=reach)


def tasks():
    rows,seen = {},set()
    for model,marker,deck,options in (("setting","configure",dials,SETTING),("resource","locate",atlas,RESOURCE)):
        for split,cards in deck.cards().items():
            for name,steps,label in cards:
                expected = None
                if label is not None:
                    expected = oracle(steps,model=="setting")
                    _check(bool(expected["escapes"]) is label,"inconsistent hand label "+name)
                for lang,ext in LANGS.items():
                    s,a,b = source.render(lang,steps,marker)
                    _check((lang,s) not in seen and s.encode()[a:b]==(marker+"(x, y)").encode(),
                           "duplicate or shifted input")
                    seen.add((lang,s))
                    key = lang+"-"+model+"-"+name
                    rows[key] = dict(id=key,file="Sketch."+ext,source=s,language=lang,start=a,end=b,split=split,
                        fact="argument_policy",options=options,proof=expected,model=model,
                        expected="unknown" if label is None else "present" if label else "absent",
                        group="protection" if label is None else "regular")
    _check(len(rows)==480,"changed panel")
    return rows


def witness(c,f):
    proof = c["proof"]
    return (f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"])
            and f["classes"]==proof["classes"] and f["admitted"]==proof["admitted"]
            and all((f[field] in proof[k] if proof[k] else f[field] is None)
                    for field,k in (("changeWitness","changes"),("policyWitness","escapes"),
                                    ("reachWitness","reach"))))


trial = site_trial.Trial(script=__file__,dependencies=(dials,atlas,source,helper_local_cases),models=MODELS,
            rules=RULES,prefix="site",queue=QUEUE,tasks=tasks,witness=witness,root=ROOT)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
