"""Metamorphic replay: route a known cell change through nested local helpers."""
from . import brush_sequence_sources as sources, edge_canvas, palette_cases, sequence_boundary_study as base, site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"sequence_helpers"
MODELS = dict.fromkeys(base.MODELS)
RULES = {k:v for k,v in base.RULES.items() if k!="site-sql"}


def tasks():
    rows = {}
    old = base.tasks()
    for mode in MODELS:
        for split,cards in edge_canvas.cards(mode).items():
            held = split=="heldout"
            for index,(name,final,issue) in enumerate(cards):
                pos = len(final)-1 if held else 1
                values = list(final)
                values[pos] = 0 if final[pos] else 8
                guard = (1+index%2) if issue is None else 0
                for lang in palette_cases.EXT:
                    key = "-".join((mode,split,name,lang))
                    row = old[key]
                    src,start,end = sources.render(lang,values,pos,final[pos],held,guard)
                    rows[key] = dict(row,source=src,start=start,end=end,options=dict(row["options"],helpers="locals"),
                                     calls=2 if held else 1)
    _check(len(rows)==len({(r["language"],r["source"]) for r in rows.values()})==400,"changed helper input")
    return rows


def witness(c,f):
    return (base.witness(c,f) and len(f["calls"])==c["calls"] and len(f["writes"])==1
            and (c["split"]!="calibration" or f["initialFirst"]!=f["first"]))


trial = site_trial.Trial(script=__file__,dependencies=(sources,edge_canvas,palette_cases,base),models=MODELS,
          rules=RULES,prefix="site",queue="sequence-boundary",tasks=tasks,witness=witness,
          root=ROOT,include=lambda r:False)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
