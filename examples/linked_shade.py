"""A PR changes only the calling file. Reuse a capture from the unchanged file."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from examples.shade_capture import RULE
from examples.word_review import FILE,scan_records
from jstring.review_context import context_json
from jstring.review_plan import parse,review_rules


PLAN = parse(Path(__file__).with_suffix(".json").read_bytes())
BEFORE = {
    FILE:b"""class Palette {
    static void emit(int layer, int shade) {}
    static void panel(int x) {
        emit(2, Ink.shift(x));
    }
}
""",
    "Ink.java":b"class Ink { static int shift(int n) { return n+1; } }",
    "Board.java":b"""class Board {
    static void draw(int tone) {
        if (tone < -1 || tone > 6) return;
        Palette.panel(tone);
    }
}
""",
}
AFTER = {**BEFORE,"Board.java":BEFORE["Board.java"].replace(b"tone > 6",b"tone > 7")}


def compare(rows,base=BEFORE,head=AFTER):
    planned = review_rules(base,head,rows,plan=PLAN,before_records=rows)
    group, = planned["groups"]
    report = group["report"]
    item, = report["items"]
    before,after = [item[s]["facts"]["guarded_range"] for s in ("before","after")]
    page = json.loads(context_json(report,queue="range-change"))
    event, = page["items"]
    return dict(before=[before["reached"],before["above"]],after=[after["reached"],after["above"]],
                first=event["integerChange"]["first"],caller=after["routes"][0][0]["sourceFile"],
                helper=after["calls"][0]["targetFile"])


def run():
    with TemporaryDirectory() as folder:
        rows = scan_records(Path(folder),BEFORE[FILE],RULE)
    return compare(rows)


if __name__=="__main__":
    print(json.dumps(run(),indent=2))
