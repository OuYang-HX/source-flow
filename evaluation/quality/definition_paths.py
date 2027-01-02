"""Replay the existing independent fixed-point labels through the public question."""
from collections import Counter
from itertools import product
import json

from jstring import Inspector, Request
from .read_paths import ARMS, TAILS, fixture


def check():
    counts = Counter()
    for i,j,k in product(range(len(ARMS)),range(len(ARMS)),range(len(TAILS))):
        text,expected = fixture(i,j,k)
        start = text.index("pad=1")
        view = Inspector({"drawing.js":text})
        for prop in ("unused","may-drop"):
            req = Request("drawing.js",start,start+3,"definition_use",dict(property=prop))
            fact = view.decide(req).answer["facts"]["definition_use"]
            present = expected=="never" if prop=="unused" else expected!="must"
            if fact["usage"]!=expected or fact["comparison"]!=("present" if present else "absent"):
                raise ValueError(f"different first-read result for arms {i},{j} and tail {k} under {prop}")
        counts[expected] += 1
    return dict(counts)


if __name__=="__main__":
    print(json.dumps(check(),sort_keys=True))
