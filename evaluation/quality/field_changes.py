"""Visible Java regressions, separate from both sealed receiver panels."""
from __future__ import annotations

import json

from evaluation.cwe.replay import engine_digest
from jstring import Inspector
from jstring.structure import enclosing

FILE = "Lesson.java"
NUMERIC = """// 色
class Box { int x; }
class Tray extends Box { int x; }
class Lesson {
    int width(Box b) { b.x=2; ((Tray)b).x=4; return b.x; }
}
"""
OBJECTS = """// 色
class Ink {}
class Canvas { Ink ink; }
class Sketch extends Canvas { Ink ink; }
class Lesson {
    Ink show() {
        Sketch s=new Sketch();
        Canvas c=s;
        Ink a=new Ink(), b=new Ink();
        c.ink=a;
        s.ink=b;
        Ink x=c.ink;
        return x;
    }
}
"""


def collect():
    site = NUMERIC.encode().rindex(b"b.x")
    nums = Inspector({FILE: NUMERIC}).at(FILE, site, site+3, facts="state,inferred_constraints")
    view = Inspector({FILE: OBJECTS})
    start = OBJECTS.encode().index(b"show")
    method = enclosing(view.evaluator.exact_node(FILE, start, start+4))
    objects = view.at(FILE, *method.byte_range, facts="aliases")
    return dict(engine=engine_digest(), numeric=nums, references=objects)


def conclusions(packet):
    nums = packet["numeric"]["facts"]
    aliases = packet["references"]["facts"]["aliases"]
    names = [v["name"] for v in aliases["variables"]]
    must = sorted([names[p["left"]], names[p["right"]]]
                  for p in aliases["pairs"] if p["relation"] == "must")
    if not all(f["complete"] for f in [aliases, *nums.values()]):
        raise ValueError("no definite conclusion")
    return dict(state=nums["state"]["value"], inferred=nums["inferred_constraints"]["values"], must=must)


if __name__ == "__main__":
    print(json.dumps(collect(), sort_keys=True, separators=(",", ":")))
