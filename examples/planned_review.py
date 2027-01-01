"""Two ast-grep rules in one scan per revision. Only the scanner is executed."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from examples import word_review as words
from jstring.review_plan import context_pages, parse, review_rules

HERE = Path(__file__).resolve().parent
PLAN = parse((HERE/"plan.json").read_bytes())
EXTRA = b"""
    static void draw(String key, String text) {}
    static void place(String key, String text) { draw(key, text); }
    static void stamp(String ink, String paper) {
        place("front", paper);
        place("back", ink);
    }
}
"""
BEFORE = words.BEFORE.rstrip()[:-1]+EXTRA
AFTER = words.AFTER.rstrip()[:-1]+EXTRA.replace(b'"back"',b'"front"')


def scan(folder,source):
    rows = words.scan_records(folder,source,HERE/"plan.yml")
    if sorted(r["ruleId"] for r in rows)!=["draw-row"]+["ui-caption"]*3:
        raise ValueError("expected a drawing row and three captions")
    return sorted(rows,key=lambda r:r["range"]["byteOffset"]["start"])


def compare(old,new):
    return review_rules({words.FILE:BEFORE},{words.FILE:AFTER},new,plan=PLAN,before_records=old)


if __name__=="__main__":
    with TemporaryDirectory() as directory:
        path = Path(directory)
        report = compare(scan(path,BEFORE),scan(path,AFTER))
        for page in context_pages(report):
            print(json.dumps(json.loads(page),indent=2,ensure_ascii=False))
