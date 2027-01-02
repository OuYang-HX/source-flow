"""One unchanged ast-grep capture. Two named callers. One changed caption."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from examples.word_review import FILE, scan_records
from jstring.review_context import context_json
from jstring.review_plan import parse, review_rules
from jstring.review_queue import select


RULE = Path(__file__).with_suffix(".yml")
PLAN = parse(RULE.with_suffix(".json").read_bytes())
BEFORE = {
    FILE:b"""class Palette {
    static void emit(String value) {}
    static void paint(String title) { emit(Labels.badge(title)); }
}
""",
    "Labels.java":b'class Labels { static String badge(String name) { return "plot-" + name; } }',
    "Board.java":b"""class Board {
    static void north() { Palette.paint("rose"); }
    static void south() { Palette.paint("lake"); }
}
""",
}
AFTER = {**BEFORE,"Board.java":BEFORE["Board.java"].replace(b"lake",b"pond")}


def compare(rows):
    if len(rows)!=1:
        raise ValueError("expected one unchanged caption match")
    def report(after):
        plan = review_rules(BEFORE,after,rows,before_records=rows,plan=PLAN)
        return plan["groups"][0]["report"]
    control = report(BEFORE)
    edited = report(AFTER)
    item, = json.loads(context_json(edited,queue="text-change"))["items"]
    return dict(unchangedQueued=len(select(control,"text-change")[0]),
                changedQueued=len(select(edited,"text-change")[0]),delta=item["textDelta"])


def run():
    with TemporaryDirectory() as folder:
        rows = scan_records(Path(folder),BEFORE[FILE],RULE)
    return compare(rows)


if __name__=="__main__":
    print(json.dumps(run(),indent=2))
