"""Whole-language differences for branch-selected classroom patterns."""
from collections import Counter

from . import pattern_canvas as deck, framing_cases as family, native_ribbons_study as native, site_trial, site_panel
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"pattern_delta"
MODELS = dict(excess=625)
ALL = dict(**family._SUFFIX,**native._SUFFIX,sql="sql")
RULES = {"site-"+ext:"case" if lang=="sql" else "identifier" for lang,ext in ALL.items()}


def parts(word):
    i = len(word)//2
    _check(not set(word).intersection('"|\\\n'),"expected a plain classroom literal")
    return word[:i]+"|"+word[i:]


def tasks():
    rows = {}
    for split,items in deck.cards().items():
        held = split=="heldout"
        counts = Counter()
        for name,a,b,reference,labels in items:
            _check(len(labels)==2 and (labels=="??" or set(labels)<=set("=<>!")),"missing order label")
            answer = "unknown" if labels=="??" else "present" if set(labels)&set(">!") else "absent"
            counts[answer] += 1
            for lang,ext in ALL.items():
                options = dict(actual=dict(kind="source-pattern"),
                               expected=dict(kind="counted",pattern=reference),relation="excess")
                if lang=="sql":
                    options["nulls"] = "possible"
                    check = "p.lit IS NULL" if held else "lit"
                    expr = f"CASE WHEN {check} THEN '{b}' ELSE '{a}' END"
                    source = f"SELECT {expr} AS title FROM canvas p;"
                    start = 7
                    indices = (0,0,1) if held else (0,1,0)
                else:
                    style = native if lang in native._SUFFIX else family
                    source,expr = style._render(lang,held,parts(a),parts(b),"local")
                    start = source.encode().rindex(b"draw(")+5
                    indices = (0,1)
                key = "-".join((lang,split,name))
                rows[key] = dict(id=key,file="Panel."+ext,source=source,start=start,end=start+len(expr.encode()),
                    language=lang,model="excess",options=options,split=split,expected=answer,
                    labels="".join(labels[i] for i in indices),fact="text_acceptance",
                    group="protection" if answer=="unknown" else "regular")
        _check(counts==dict(present=4,absent=4,unknown=2),"changed comparison balance")
    _check(len(rows)==len({r["source"]+r["language"] for r in rows.values()})==220,"different source count")
    return rows


def witness(c,f):
    extra = [i for i,v in enumerate(c["labels"]) if v in ">!"]
    missing = [i for i,v in enumerate(c["labels"]) if v in "<!"]
    return (f["relation"]=="excess" and f["actualKind"]=="source-pattern" and f["expectedKind"]=="counted"
            and f["inputs"]==len(c["labels"]) and not f["excluded"] and f["disputed"]==extra
            and f["excessRows"]==extra and f["missingRows"]==missing)


class PerPattern(site_trial.Trial):
    def layer(self,scores):
        # A policy is part of the case. Preserve the actual contract for
        # every id instead of picking one arbitrary example as the cell.
        rows,policies = self.tasks(),{}
        for key,row in rows.items():
            policies.setdefault(row["language"],{})[key] = row["options"]
        grouped = {key:dict(row,options=dict(byCase=policies[row["language"]])) for key,row in rows.items()}
        return site_trial._json(list(site_panel.layer(scores,grouped,self.models,self.rules,"positions.yml")))


trial = PerPattern(script=__file__,dependencies=(deck,family,native),models=MODELS,rules=RULES,
                        prefix="site",queue="text-acceptance",tasks=tasks,witness=witness,root=ROOT)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
