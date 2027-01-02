"""Check when an unchanged ast-grep hit is reached after a guard edit."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from examples.word_review import FILE, scan_records
from jstring.review_plan import parse, review_rules
from jstring.review_queue import select


RULE = Path(__file__).with_suffix(".yml")
PLAN = parse(RULE.with_suffix(".json").read_bytes())
BEFORE = b"""class Palette {
    static void paint(boolean ready, boolean ink) {
        boolean active = ready;
        if (!active) { return; }
        Canvas.probe(ink);
    }
}
"""
AFTER = BEFORE.replace(b"active = ready;",b"active = ready || ink;")


def compare(old,new):
    def report(src,rows):
        group, = review_rules({FILE:BEFORE},{FILE:src},rows,before_records=old,plan=PLAN)["groups"]
        return group["report"]
    stable = report(BEFORE,old)
    edited = report(AFTER,new)
    item, = edited["items"]
    values = [item[s]["facts"]["evaluation_gate"] for s in ("before","after")]
    return dict(stableQueued=bool(select(stable,"evaluation-gate")[0]),
                editedQueued=bool(select(edited,"evaluation-gate")[0]),
                reached=[v["reached"] for v in values],firstExtra=values[1]["firstExtra"])


def run():
    with TemporaryDirectory() as folder:
        return compare(scan_records(Path(folder),BEFORE,RULE),scan_records(Path(folder),AFTER,RULE))


if __name__=="__main__":
    print(json.dumps(run(),indent=2))
