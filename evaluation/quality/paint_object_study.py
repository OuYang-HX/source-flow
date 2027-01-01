"""Java argument graphs for two explicitly declared classroom storage roles."""
from . import paint_archive_cards as fields, paint_save_cards as paths, site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"paint_object"
MODELS = dict(attribute=579,save=594)
RULES = {"call-java":"method_invocation"}
QUEUE = "object-contract"
TYPES = "final class Ink implements java.io.Serializable {}\nfinal class Chalk {}\n"


def tasks():
    rows,seen = {},set()

    def add(split,name,model,support,parameters,prefix,call,trace):
        source = support+"\nclass Page { "+parameters+" static void paint(boolean p, boolean q) { "
        source += prefix+" "
        a = len(source.encode())
        source += call
        b = len(source.encode())
        source += "; } }\n"
        _check(source not in seen and name not in rows and (trace=="?" or len(trace)==4 and trace!="----"
               and set(trace)<=set("01-")),"changed case")
        seen.add(source)
        opts = dict(model="defaultFields",index=1 if model=="attribute" else 0,
                    flow=dict(helpers="direct",booleanInputs=[0,1]))
        rows[name] = dict(id=name,file="Page.java",language="java",model=model,source=source,
            start=a,end=b,split=split,trace=trace,options=opts,fact="object_contract",
            expected="unknown" if trace=="?" else "present" if "1" in trace else "absent",
            group="protection" if trace=="?" else "regular")

    for split,cards in fields.cards().items():
        for name,types,root,label in cards:
            add(split,name,"attribute",types,"","",'remember("tone", new '+root+'())',
                {"present":"1111","absent":"0000","unknown":"?"}[label])
    for split,cards in paths.cards().items():
        for name,helpers,prefix,expr,trace in cards:
            add(split,name,"save",TYPES,helpers,prefix,"store("+expr+")",trace)
    _check(len(rows)==48,"changed denominator")
    return rows


def witness(c,f):
    return (f["index"]==c["options"]["index"] and f["flow"]==c["options"]["flow"]
            and f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"])
            and f["inputs"]==4 and f["reached"]==[i for i,v in enumerate(c["trace"]) if v!="-"]
            and f["matching"]==[i for i,v in enumerate(c["trace"]) if v=="1"]
            and bool(f["witness"])==("1" in c["trace"]))


trial = site_trial.Trial(script=__file__,dependencies=(fields,paths),models=MODELS,rules=RULES,prefix="call",
                         queue=QUEUE,tasks=tasks,witness=witness,root=ROOT)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
