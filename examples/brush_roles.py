"""One Java drawing rule, two hand-off questions, independent PR queues."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from examples.word_review import FILE, scan_records
from jstring.review_plan import context_pages, parse, review_rules


HERE = Path(__file__).resolve().parent
RULE = HERE/"brush_roles.yml"
PLAN = parse((HERE/"brush_roles.json").read_bytes())
BEFORE = b"""class Palette {
    static void emit(int[] brush, int[] backup, int[] canvas) {}
    static void paint() {
        int[] brush = new int[]{2, 3};
        int[] backup = new int[]{2, 3};
        int[] canvas = new int[]{8, 5};
        emit(brush, backup, canvas);
    }
}
"""
AFTER = BEFORE.replace(b"new int[]{8, 5}", b"brush")


def compare(old, new):
    return review_rules({FILE: BEFORE}, {FILE: AFTER}, new, plan=PLAN, before_records=old)


def run():
    with TemporaryDirectory() as folder:
        return compare(*(scan_records(Path(folder),src,RULE) for src in (BEFORE,AFTER)))


if __name__ == "__main__":
    for raw in context_pages(run()):
        page = json.loads(raw)
        index, = page["group"]["questionIndex"]
        contract = PLAN["draw-strips"][index]["contract"]
        print(contract["originArgument"], contract["argument"], "needs review", len(page["context"]["items"]))
