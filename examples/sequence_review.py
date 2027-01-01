"""Compare a strip at a single argument using a minimal ast-grep-shaped record."""
from jstring.review import review

PATH = "drawing.py"
DRAW = b"""def tint(strip):
    strip[2] = 5

def draw():
    a = [2, 9, 8, 0]
    tint(a)
    emit(a, a[0])
    a[2] = 5
"""

POLICY = dict(model="counted", start=1, marker=0, selection="argument",
              countArgument=1, helpers="locals")


def capture(source):
    # In a real PR pass the original, unmodified JSON records for each side.
    start = source.index(b"emit(")
    arg = start + len(b"emit(")
    return dict(file=PATH, ruleId="strip", text="emit(a, a[0])",
                range=dict(byteOffset=dict(start=start, end=start+len(b"emit(a, a[0])"))),
                metaVariables=dict(single=dict(STRIP=dict(text="a",
                    range=dict(byteOffset=dict(start=arg, end=arg+1))))))


def example():
    updated = DRAW.replace(b"strip[2] = 5", b"strip[2] = 0")
    return review({PATH:DRAW}, {PATH:updated}, [capture(updated)],
                  before_records=[capture(DRAW)], captures="STRIP",
                  facts="sequence_boundary", contract=POLICY)


if __name__ == "__main__":
    item = example()["items"][0]
    for side in ("before", "after"):
        f = item[side]["facts"]["sequence_boundary"]
        print(side, f["relation"], "declared", f["declared"], "first", f["first"])
