"""The selected line stays the same. Only an upstream guard changes."""
from pathlib import Path
from tempfile import TemporaryDirectory

from examples.word_review import FILE, scan_records
from jstring.review_plan import parse, review_rules

RULE = Path(__file__).with_suffix(".yml")
PLAN = parse(RULE.with_suffix(".json").read_bytes())
BEFORE = b"""class Palette {
    static void emit(int layer, int shade) {}
    static int next(int level) { return level + 1; }
    static void panel(int x) {
        emit(2, next(x));
    }
    static void paint(int t) {
        if (t < -1 || t > 6) return;
        panel(t);
    }
}
"""
AFTER = BEFORE.replace(b"t > 6", b"t > 7")


def compare(old, new):
    return review_rules({FILE: BEFORE}, {FILE: AFTER}, new, plan=PLAN, before_records=old)


def run():
    with TemporaryDirectory() as folder:
        report = compare(*(scan_records(Path(folder),source,RULE) for source in (BEFORE,AFTER)))
    group, = report["groups"]
    item, = group["report"]["items"]
    for version in ("before", "after"):
        info = item[version]["facts"]["guarded_range"]
        print(version, info["comparison"], info["reached"], info["above"])
    return report


if __name__ == "__main__":
    run()
