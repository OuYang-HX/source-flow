"""Fixed classroom tile exercises. Source strings are data only."""
from hashlib import sha256
from inspect import getsource
import json
from pathlib import Path

from .palette_cases import EXT, render


# Width, requested rows, actual length, checked columns, contrasting rows.
# Each digit pair denotes two columns. Row numbers are zero based.
DESIGNS = (
    (2, 1, 1, "01", ()),
    (2, 1, 2, "01", ()),
    (2, 5, 10, "01", (0, 4)),
    (2, 2, 6, "01", ()),
    (3, 4, 9, "02", ()),
    (3, 2, 7, "01 12", ()),
    (3, 3, 8, "01 02 12", (1,)),
    (3, 4, 12, "01 12", ()),
    (4, 2, 8, "03 12", (0, 1)),
    (4, 5, 16, "01 23", (2,)),
    (4, 3, 15, "02 13", (0, 2)),
    (4, 1, 4, "01 12 23", ()),
    (5, 2, 15, "04 13", (2,)),
    (5, 3, 13, "02 24", ()),
    (5, 4, 20, "01 04 23", (1, 3)),
    (5, 5, 25, "03 14", ()),
    (6, 5, 32, "05 14 23", (0, 4)),
    (6, 3, 12, "01 23 45", ()),
    (6, 4, 24, "03 15 24", ()),
    (6, 1, 18, "15 25 35", (1, 2)),
    (2, 5, 12, "01", (5,)),
    (3, 5, 14, "12", (0, 3)),
    (4, 5, 22, "03 12", ()),
    (6, 5, 30, "02 04 24", (4,)),
)


def pattern(k):
    width, rows, size, checks, accents = DESIGNS[k]
    equal = [list(map(int, pair)) for pair in checks.split()]
    # Unchecked columns keep their own shade. All checked columns start alike.
    checked = {i for pair in equal for i in pair}
    colors = []
    for p in range(size):
        r, i = divmod(p, width)
        shade = (k * 7 + r * 3) % 17
        if i not in checked:
            shade += i + 1
        elif r in accents and i == equal[r % len(equal)][1]:
            shade += 8
        colors.append(shade)
    return dict(width=width, rows=rows, equal=equal), colors


def drawing(k, mode, colors):
    """Derive the selected row directly from the fixed edit history."""
    last = len(colors) - 1
    p = (k * 3 + 1) % len(colors)
    if k == 4:
        p = last - 2
    elif k in (7, 11, 18):
        p = last - 1
    q = (p + 1) % len(colors)
    ink = (k + 3) % 11
    if k in (3, 4, 7, 11, 18):
        ink = colors[last]
    ops = [("a", tuple(colors)), ("b", "a"), (("b", p), ink),
           ("c", "b"), (("a", q), ("c", p)), (("c", last), ("b", q))]
    name = "abc"[k % 3]
    final = colors.copy()
    if mode == "shared":
        # b[p], then a[q], then c[last] all carry the same ink.
        final[p] = final[q] = final[last] = ink
    elif name == "a":
        final[q] = ink
    else:
        final[p] = ink
        if name == "c":
            final[last] = ink if p == q else colors[q]
    return ops, (name, (k + 2) % len(colors)), final


def measure(layout, values):
    w = layout["width"]
    delta = len(values) - w * layout["rows"]
    complete, tail = divmod(len(values), w)
    misses = [[r, i, j] for r in range(complete) for i, j in layout["equal"]
              if values[r*w+i] != values[r*w+j]]
    return dict(values=values, shortfall=max(0, -delta), surplus=max(0, delta),
                completeRows=complete, trailing=tail, misses=misses)


def frozen() -> list[dict]:
    cases = []
    for lang, ext in {**EXT, "sql": "sql"}.items():
        modes = {"go": ("shared", "value"), "rust": ("value",),
                 "sql": ("projection",)}.get(lang, ("shared",))
        for mode in modes:
            for j in range(27):
                guard = max(0, j - 23)
                k = (4 * guard + 1) if guard else j
                layout, colors = pattern(k)
                if lang == "sql":
                    values = colors
                    body = (", ", ",", ",\n    ")[k % 3].join(map(str, values))
                    body += ("", ", 7 AS shade", ", 'blue'", ", 2 + 5")[guard]
                    source = ("SELECT ", "select ", "Select ")[k % 3] + body + ";"
                    start, end = 0, len(source[:-1].encode())
                else:
                    ops, read, values = drawing(k, mode, colors)
                    source, start, end = render(lang, mode, ops, read, guard)
                key = f"tiles-{lang}-{mode}-{j:02d}"
                cases.append(dict(id=key, language=lang, file=f"{key}.{ext}",
                                  source=source, start=start, end=end, layout=layout,
                                  group="protection" if guard else "regular",
                                  truth=None if guard else measure(layout, values)))
    return cases


def registration() -> dict:
    def digest(data):
        return sha256(json.dumps(data, sort_keys=True, ensure_ascii=False,
                                 separators=(",", ":")).encode()).hexdigest()
    cases = frozen()
    return dict(count=len(cases),
                generator_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                render_sha256=sha256(getsource(render).encode()).hexdigest(),
                inputs_sha256=digest([{k: v for k, v in c.items() if k != "truth"}
                                      for c in cases]),
                labels_sha256=digest([dict(id=c["id"], truth=c["truth"]) for c in cases]))
