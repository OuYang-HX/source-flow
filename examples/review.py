"""Run from the source-flow root with python -m examples.review."""
import json
from pathlib import Path

from jstring.review import review
from jstring.review_context import context_pages


def main():
    # Use the same stored queries on both snapshots. Only one definition changes.
    folder = Path("examples/linked")
    before = {p.as_posix(): p.read_bytes() for p in folder.glob("*/*") if p.is_file()}
    dependency = "examples/linked/py/labels.py"
    after = {**before, dependency: before[dependency].replace("今日".encode(), "明日".encode())}
    records = [json.loads(row) for row in (folder / "matches.ndjson").read_text("utf-8").splitlines()]
    report = review(before, after, records, captures="TITLE", include_values=True)
    print(json.dumps(report["summary"]))
    for item in report["items"]:
        if item["status"] == "impacted":
            print(item["file"], item["after"]["line"], item["before"]["values"],
                  "->", item["after"]["values"], item["reasons"])
    # Each page can be consumed independently by a local reviewer.
    pages = [json.loads(packet) for packet in context_pages(report, max_bytes=2048)]
    print("Items per page:", [len(page["items"]) for page in pages])


if __name__ == "__main__":
    main()
