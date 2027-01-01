"""Independent mutable cells and immutable snapshots for the caption questions."""
from . import caption_write_cards, caption_write_sources, helper_local_cases
from .replay import _check


def _expect(steps):
    cells = {"a":[],"b":[]}
    cells["c"] = cells["a"]
    texts = {"p":"p","k":"k"}
    for step in steps:
        verb,dest,*args = step.split()
        if verb in ("put","push","wrap"):
            value, = args
            item = texts[value]
            cells[dest].append(item if verb!="wrap" else "["+item+"]")
        elif verb=="both":
            right,x,y = args
            cells[dest].append(texts[x])
            cells[right].append(texts[y])
        elif verb=="set":
            cells[dest] = cells[args[0]]
        elif verb=="new":
            cells[dest] = []
        elif verb=="save":
            _check(dest not in texts,"duplicate local")
            texts[dest] = "".join(cells[args[0]])
        else:
            _check(verb in ("cycle","opaque"),"unknown operation")
            return "?"
    return "parameter-component" if "p" in "".join(cells["a"]) else "literal-only"


def cases():
    rows,seen = [],set()
    for split,cards in caption_write_cards.cards().items():
        for name,steps,label in cards:
            _check(_expect(steps)==label,"inconsistent caption origin")
            for lang in ("java","python","javascript","typescript","tsx","arkts"):
                text,start,end = caption_write_sources.render(lang,steps)
                _check((lang,text) not in seen,"repeated caption")
                seen.add((lang,text))
                target = text.encode()[start:end].decode()
                rows.append(dict(id=f"{lang}-{name}",file="Caption."+helper_local_cases._EXTENSIONS[lang],
                                 split=split,source=text,target=target,
                                 comparison=None if label=="?" else label,
                                 agreement={"literal-only":"uniform","parameter-component":"input","?":None}[label]))
    return rows
