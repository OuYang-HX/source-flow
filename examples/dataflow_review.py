"""A two-file UI review using real ast-grep captures and no project build."""
import json
from pathlib import Path

from jstring import Inspector
from jstring.review import review
from jstring.review_context import context_pages

ROOT = Path(__file__).resolve().parents[1]
PANEL = "examples/dataflow/Panel.java"
LAYOUT = "examples/dataflow/Layout.java"


def example():
    files = {path: (ROOT / path).read_bytes() for path in (PANEL, LAYOUT)}
    rows = [json.loads(line) for line in (ROOT / "examples/dataflow/matches.ndjson")
            .read_text(encoding="utf-8").splitlines()]
    spans = [row["metaVariables"]["single"]["WIDTH"]["range"]["byteOffset"] for row in rows]
    inspector = Inspector(files)
    answers = inspector.at_many(PANEL, [(p["start"], p["end"]) for p in spans],
                                facts="state,constraints,reaching")

    # Neither edit moves or alters any capture, so the same checked records
    # describe both snapshots. For arbitrary edits regenerate both record sets.
    updated = {PANEL: files[PANEL].replace(b"margin = 2", b"margin = 6"),
               LAYOUT: files[LAYOUT].replace(b"row.width = width;", b"row.width = width + 2;")}
    report = review(files, updated, rows, before_records=rows, captures="WIDTH", facts="state")
    return answers, report


def main():
    answers, report = example()
    for row, item in zip(answers, report["items"], strict=True):
        facts = row["facts"]
        state, limits = facts["state"], facts["constraints"]
        print(row["scope"][-1], state.get("value", limits.get("interval")), item["status"])
    page = json.loads(next(context_pages(report)))
    print("Needs review", [i["after"]["scope"][-1] for i in page["items"]])


if __name__ == "__main__":
    main()
