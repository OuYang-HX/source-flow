"""Boolean equivalence against a declared, non-secret palette condition."""
import ast
from collections import Counter
from itertools import product
from . import palette_logic_cards, site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"palette_logic"
MODELS = dict(truth=480)
HEADS = {"java": ("java","class Swatch { static boolean paint(boolean x,boolean y,boolean z){ return ","; }}"),
         "python": ("py","def paint(x: bool,y: bool,z: bool):\n    return ","\n"),
         "javascript": ("js","function paint(x,y,z){ return ","; }"),
         "go": ("go","package swatch\nfunc paint(x, y, z bool) bool { return "," }"),
         "c": ("c","_Bool paint(_Bool x,_Bool y,_Bool z){ return ","; }"),
         "cpp": ("cpp","bool paint(bool x,bool y,bool z){ return ","; }"),
         "rust": ("rs","fn paint(x:bool,y:bool,z:bool)->bool { return ","; }"),
         "sql": ("sql","SELECT "," FROM swatch;")}
HEADS.update({lang:(ext,"function paint(x:boolean,y:boolean,z:boolean):boolean { return ","; }")
              for lang,ext in (("typescript","ts"),("tsx","tsx"),("arkts","ets"))})
RULES = {"site-"+ext:("boolean_operator" if lang=="python" else "binary_expression")
         for lang,(ext,_,_) in HEADS.items()}


def difference(expr,sql):
    # Independent lattice oracle: FALSE < UNKNOWN < TRUE. No target execution.
    tree = ast.parse(expr,mode="eval").body

    def value(node,row):
        if isinstance(node,ast.Name):
            return row["xyz".index(node.id)]
        _check(isinstance(node,ast.BinOp) and type(node.op) in (ast.BitAnd,ast.BitOr),"card syntax")
        op = min if type(node.op) is ast.BitAnd else max
        return op(value(node.left,row),value(node.right,row))

    delta = passed = 0
    for row in product((0,2,1) if sql else (0,2),repeat=3):
        actual = value(tree,row)
        expected = min(row[0],max(row[1],row[2]))
        delta += actual!=expected
        passed += (actual==2)!=(expected==2)
    return delta,passed


def tasks():
    rows,counts = {},Counter()
    for split,name,expr,changed in palette_logic_cards.cards():
        label = "unknown" if changed is None else "present" if changed else "absent"
        counts[split,label] += 1
        _check(expr.index("x")<expr.index("y")<expr.index("z"),"input order")
        for lang,(ext,head,tail) in HEADS.items():
            sql = lang=="sql"
            both,either = ("AND","OR") if sql else ("and","or") if lang=="python" else ("&&","||")
            term = expr.replace("&",both).replace("|",either)
            options = dict(inputs="columns" if sql else "parameters",relation="truth",
                           expected=["and",["input",0],["or",["input",1],["input",2]]])
            if sql:
                options.update(nulls="possible")
            delta = passed = None
            if changed is not None:
                delta,passed = difference(expr,sql)
                _check(bool(delta) is changed,"label disagrees with independent truth table")
            key = "-".join((split,name,lang))
            rows[key] = dict(id=key,file="Swatch."+ext,language=lang,source=head+term+tail,
                start=len(head.encode()),end=len((head+term).encode()),split=split,model="truth",
                options=options,fact="boolean_contract",expected=label,delta=delta,passed=passed,
                group="regular" if changed is not None else "protection")
    _check(counts=={(s,k):n for s in ("calibration","heldout")
                   for k,n in (("present",4),("absent",4),("unknown",2))},"card sizes")
    _check(len(rows)==len({(r["language"],r["source"]) for r in rows.values()})==220,"duplicate inputs")
    return rows


def witness(c,f):
    return (f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"])
            and f["different"]==c["delta"] and f["whereChanged"]==c["passed"]
            and f["rows"]==(27 if c["language"]=="sql" else 8))


trial = site_trial.Trial(script=__file__,dependencies=(palette_logic_cards,),models=MODELS,rules=RULES,
        prefix="site",queue="boolean-contract",tasks=tasks,witness=witness,root=ROOT)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
