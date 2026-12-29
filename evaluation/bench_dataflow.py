"""Compare first and repeated expression queries on source-only UI snippets."""
from __future__ import annotations

import sys
from pathlib import Path
from statistics import median
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jstring import Inspector


def fixture():
    templates = {
        "java": """package uiID;
class Row { int width; }
class PanelID {
    static int pad(int n){ return n+1; }
    static int width(boolean compact){
        int n=1;
        n=3;
        Row row=new Row();
        Row mirror=row;
        mirror.width=pad(n);
        int tail; if(compact){tail=3;}else{tail=5;}
        return row.width+tail;
    }
}""",
        "ts": """function pad(n:number){return n+1;}
function width(compact:boolean){
    let n=1;
    n=3;
    const row={width:0};
    const mirror=row;
    mirror.width=pad(n);
    let tail; if(compact){tail=3;}else{tail=5;}
    return row.width+tail;
}""",
        "py": """def pad(n): return n+1
def width(compact):
    n=1
    n=3
    row={}
    mirror=row
    mirror["width"]=pad(n)
    if compact:
        tail=3
    else:
        tail=5
    return row["width"]+tail
""",
    }
    sources, spans = {}, {}
    for i in range(50):
        for ext, template in templates.items():
            file = f"Panel{i}.{ext}"
            body = template.replace("ID", str(i))
            sources[file] = body.encode()
            last = 'row["width"]+tail' if ext == "py" else "row.width+tail"
            spans[file] = [(body.rindex(t), body.rindex(t)+len(t)) for t in ("pad(n)", last)]
    return sources, spans


def main():
    files, spans = fixture()
    print("150 Java, TypeScript and Python files, 300 expressions, median of 7 after warmup")
    for name in ("state", "state,constraints", "reachability", "state,reachability", "reaching", "dominance"):
        times = []
        for _ in range(8):
            start = perf_counter()
            view = Inspector(files)
            ready = perf_counter()
            cold = [view.at_many(f, queries, facts=name) for f, queries in spans.items()]
            again = perf_counter()
            warm = [view.at_many(f, queries, facts=name) for f, queries in spans.items()]
            end = perf_counter()
            assert cold == warm
            for batch in cold:
                assert all(fact["complete"] for row in batch for fact in row["facts"].values()), batch
                if name.startswith("state"):
                    assert [r["facts"]["state"]["value"] for r in batch] == [4, [7, 9]]
                if "reachability" in name:
                    assert all(r["facts"]["reachability"]["mayReach"] for r in batch)
            times.append((ready-start, again-start, end-again))
            del view, cold, warm
        setup, first, repeat = [1000*median(col) for col in zip(*times[1:], strict=True)]
        print(f"{name:18} snapshot {setup:6.2f} ms, first incl. snapshot {first:7.2f} ms, repeat {repeat:6.2f} ms")


if __name__ == "__main__":
    main()
