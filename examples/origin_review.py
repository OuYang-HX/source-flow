"""Reveal which caller contributed the changed argument, without quoting its text."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from examples.linked_caption import AFTER, BEFORE, FILE, PLAN, RULE, scan_records
from jstring.review_plan import context_pages, review_rules


def explain(rows):
    if len(rows) != 1:
        raise ValueError("expected one caption capture")
    batch = review_rules(BEFORE, AFTER, [], before_records=rows, after_changes=True, plan=PLAN)
    page, = context_pages(batch, explain_origins=True)
    item, = json.loads(page)["context"]["items"]
    out = dict(reused=batch["recordReuse"]["reusedRecords"])
    for name in ("before", "after"):
        summary = item[name]["facts"]["argument_sources"]["originPaths"]
        first = summary["paths"][0]
        if not first.get("changedCaller"):
            raise ValueError("no changed caller evidence")
        out[name] = first["hops"]
    return out


def run():
    with TemporaryDirectory() as directory:
        rows = scan_records(Path(directory), BEFORE[FILE], RULE)
    return explain(rows)


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
