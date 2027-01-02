"""One changed helper, two unchanged ast-grep hits and four independent questions."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from examples.word_review import FILE, scan_records
from jstring.review_plan import context_pages, parse, review_rules


RULE = Path(__file__).with_suffix(".yml").resolve()
PLAN = parse(RULE.with_suffix(".json").read_bytes())
BEFORE = {
    FILE:b"""class Palette {
    static void seal(int[][] page) {}
    static void emit(int[][] page, int[][] copy, int[][] spare) {}
    static boolean draw() {
        int[][] page = {{1, 2}};
        int[][] copy = {{0, 0}};
        int[][] spare = {{0, 0}};
        seal(page);
        Brush.update(page, copy);
        emit(page, copy, spare);
        return page == copy;
    }
}
""",
    "Brush.java":b"""class Brush {
    static void update(int[][] page, int[][] copy) {
        copy[0] = page[0].clone();
        copy[0][1] = 9;
    }
}
"""}
AFTER = {**BEFORE, "Brush.java": BEFORE["Brush.java"].replace(b".clone()", b"")}


def compare(records):
    # Only the unchanged drawing contains observation sites. Its byte ranges
    # are identical in both snapshots. Resolve the helper separately per side.
    return review_rules(BEFORE, AFTER, records, plan=PLAN, before_records=records)


def run():
    return _scan(False)


def summary(batch):
    result = {}
    for page in map(json.loads, context_pages(batch)):
        group = page["group"]
        label = group["fact"]
        if label == "object_sharing":
            i, = group["questionIndex"]
            target = PLAN["palette-handoff"][i]["contract"]["argument"]
            label += "[0," + str(target) + "]"
        result[label] = len(page["context"]["items"])
    return result


def run_delta():
    return _scan(True)


def _scan(delta):
    from jstring.review_delta import changed_sources

    with TemporaryDirectory() as folder:
        def hits(files):
            return [row for name,src in files.items()
                    for row in scan_records(Path(folder),src,RULE,filename=name)]

        baseline = hits(BEFORE)
        updates = hits(changed_sources(BEFORE, AFTER) if delta else AFTER)
    return review_rules(BEFORE, AFTER, updates, before_records=baseline, plan=PLAN, after_changes=delta)


if __name__ == "__main__":
    batch = run_delta()
    print(json.dumps(dict(positions=batch["recordReuse"], pending=summary(batch)), indent=2, sort_keys=True))
