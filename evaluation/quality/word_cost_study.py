"""Hold the text contract constant, vary the lengths and roles of its guards."""
from . import guard_words_study as base
from .paired_sites import Pair
from .replay import _check, _json
from .scaling import HERE, read

ROOT = HERE/"results"/"word_cost"
OPTIONS = dict(selection="sequence",model="dfa",alphabet="~",initial=0,question="possible",
               transitions=[[1,0],[1,1]],accepting="01",conditions="local")


def examples(n):
    a,b = "abcdefghijklmnop"[:n],"PONMLKJIHGFEDCBA"[:n]
    x,y = ("eq","x",a),("eq","y",b)
    # Each positive allows both an all-plain assignment and a free occurrence of ~.
    yield "mixed",("starts","x",a),("x",)
    yield "mixed",("or",x,y),("x","y")
    yield "mixed",("and",("starts","x",a),("ends","y",b)),("x","y","x")
    yield "mixed",("and",x,("contains","y",b)),("y","x","y")
    # Negatives force one or both inputs to plain words or exclude the observer token.
    yield "never",x,("x",)
    yield "never",("and",x,y),("x","y")
    yield "never",("or",x,("eq","x",b)),("x","x")
    yield "never",("and",("not",("contains","x","~")),y),("y","x","y","x")
    yield "unknown",("and",x,"?"),("x","y")
    yield "unknown",("or",("ends","y",b),"?"),("y","x","y")


def groups():
    _check(base.register()==read(base.ROOT/"checks.json")["registration"],"different guard set")
    groups = dict(reference=list(base.tasks().values()),short=[],long=[])
    for n in (4,8,12,16):
        split = "short" if n<=8 else "long"
        for label,test,parts in examples(n):
            for lang in sorted(base.LANGS):
                src,a,b = base._render(lang,split=="long",test,parts)
                groups[split].append(dict(language=lang,file="Sketch."+base.base.syntax._EXTENSIONS[lang],
                    source=src,start=a,end=b,fact="argument_language",options=OPTIONS,outcome=label,
                    group="protection" if label=="unknown" else "regular",
                    expected={"mixed":"present","never":"absent","unknown":"unknown"}[label]))
    _check(len({(c["language"],c["source"]) for g in groups.values() for c in g})==616,
           "duplicate captions")
    return groups


pair = Pair(groups=groups,options={},queue=base.QUEUE,label=base.base.calls.label,witness=base._witness,
            root=ROOT,sources=(__file__,base.__file__,base.ROOT/"checks.json"))
collect,observations = pair.collect,pair.observations

if __name__=="__main__":
    print(observations())
