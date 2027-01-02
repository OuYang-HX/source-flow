"""Two revisions, one observed Java call, independently scanned on both sides."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from examples.open_caption import OPEN,PANEL,RULE
from examples.word_review import scan_records
from jstring.review_plan import parse,review_rules
from jstring.review_queue import select


PLAN = parse(Path(__file__).with_suffix(".json").read_bytes())
BEFORE = b"""class Board {
    static void draw(boolean day, String title) {
        String label = day ? "ink-" + title : "sky-" + title;
        Palette.paint(label);
    }
}
"""


def compare(old,new):
    def one(edited):
        batch = review_rules({**OPEN,"Board.java":BEFORE},{**OPEN,"Board.java":edited},
                             new,before_records=old,plan=PLAN)
        group, = batch["groups"]
        report = group["report"]
        item, = report["items"]
        delta = item["textDelta"]
        return dict(comparison=delta["comparison"],queued=bool(select(report,"text-change")[0]),
                    same=delta.get("same"),changed=delta.get("changed"),
                    arrived=delta.get("arrived"),departed=delta.get("departed"))
    original = b'day ? "ink-" + title : "sky-" + title'
    return dict(rewrite=one(BEFORE.replace(original,b'(day ? "ink-" : "sky-") + title')),
                reversed=one(BEFORE.replace(original,b'day ? "sky-" + title : "ink-" + title')),
                gated=one(BEFORE.replace(b"Palette.paint(label);",b"if (day) { Palette.paint(label); }")))


def run():
    with TemporaryDirectory() as folder:
        old = scan_records(Path(folder),PANEL,RULE)
        new = scan_records(Path(folder),PANEL,RULE)
    return compare(old,new)


if __name__=="__main__":
    print(json.dumps(run(),indent=2))
