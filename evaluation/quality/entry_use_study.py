"""An entry, an external type name and an operation in inert Java text."""
from collections import Counter

from . import site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"entry_use"
QUEUE = "call-contexts"
RULES = {"use-java":"expression_statement"}
# The entry role is supplied externally. No class is loaded and no expression runs.
ROLES = {
    "connection": (245,"service","java.sql.DriverManager","getConnection",'"drawing:paper"'),
    "webSocket": (246,"service","java.net.Socket","new",""),
    "stop": (382,"service","java.lang.System","exit","0"),
    "thread": (383,"service","java.lang.Thread","new",""),
    "widget": (575,"paintBean","javax.swing.JPanel","new",""),
    "reader": (576,"paintBean","java.io.StringReader","new",'"blue"'),
    "beanSocket": (577,"paintBean","java.net.ServerSocket","new",""),
    "loader": (578,"paintBean","java.lang.ClassLoader","getSystemClassLoader",""),
}
MODELS = {k:v[0] for k,v in ROLES.items()}


def _examples(entry,path,operation,args):
    scope,_,name = path.rpartition(".")
    def make(x):
        return ("new "+x if operation=="new" else x+"."+operation)+"("+args+");"
    simple,full = make(name),make(path)
    use = "" if scope=="java.lang" else "import "+path+";\n"
    other = "import studio."+name+";\n"
    wildcard = "import "+scope+".*;\n"
    # import text, statement, owner match, number of incoming edges, layout
    return {
        "calibration": [
            (use,simple,True,0,"direct"),
            ("",full,True,1,"step"),
            (other,simple,False,1,"step"),
            (use,simple,True,None,"apart"),
            (wildcard,simple,None,None,"step"),
            (use,simple,None,None,"overload"),
        ],
        "heldout": [
            ("",full,True,2,"pair"),
            (use,simple,True,3,"three"),
            (other,simple,False,2,"pair"),
            ("",full,True,None,"cycle"),
            (use,simple,None,None,"defer"),
            ("",full,None,None,"foreign"),
        ]
    }


def _render(entry,preamble,statement,style):
    def fn(name,body):
        return "    void "+name+"() throws Exception { "+body+" }\n"
    mark = "@"
    if style=="direct":
        body = fn(entry,mark)
    else:
        first = {"step":"stamp();","apart":"", "pair":"this.line();","three":"this.sheet();",
                 "cycle":"","overload":"stamp();","defer":"stamp();","foreign":"peer.stamp();"}[style]
        body = fn(entry,first)
        if style in ("pair","three","cycle"):
            body += fn("line","this.stamp();")
        if style=="three":
            body += fn("sheet","line();")
        if style=="foreign":
            body += "    Page peer;\n"
        if style=="overload":
            body += "    void stamp(int x) { }\n"
        if style=="defer":
            body += "    interface Sketch { void draw() throws Exception; }\n"
            mark = "Sketch image = () -> { @ };"
        if style=="cycle":
            mark += " line();"
        body += fn("stamp",mark)
    before,after = body.split("@")
    prefix = preamble+"class Page {\n"+before
    return prefix+statement+after+"}\n",len(prefix.encode())


def tasks():
    rows = {}
    for model,(_,entry,path,operation,args) in ROLES.items():
        opts = dict(model="entry-use",entry=entry,receiver="exact",ownerType=path,operation=operation)
        for split,deck in _examples(entry,path,operation,args).items():
            labels = Counter()
            for number,(preamble,statement,same,hops,style) in enumerate(deck):
                src,start = _render(entry,preamble,statement,style)
                key = f"{model}-{split}-{number}"
                unknown = same is None
                expected = "unknown" if unknown else "present" if same and hops is not None else "absent"
                labels[expected] += 1
                rows[key] = dict(id=key,file="Page.java",language="java",model=model,source=src,
                                 start=start,end=start+len(statement.encode()),split=split,options=opts,
                                 fact="call_contexts",expected=expected,same=same,hops=hops,
                                 group="protection" if unknown else "regular")
            _check(labels==dict(present=2,absent=2,unknown=2),"changed role balance")
    _check(len(rows)==len({r["source"] for r in rows.values()})==96,"duplicate entry uses")
    return rows


def witness(c,f):
    return (f.get("model")=="entry-use" and f.get("ownerMatch") is c["same"] and f.get("operationMatch") is True
            and f.get("linked") is (c["hops"] is not None) and f["hops"]==c["hops"]
            and f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"]))


trial = site_trial.Trial(script=__file__,dependencies=(),models=MODELS,rules=RULES,prefix="use",
                         queue=QUEUE,tasks=tasks,witness=witness,root=ROOT)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
