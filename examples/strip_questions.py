"""Use one capture for two independent checks, without loading the inspected module."""
import json
from pathlib import Path

from examples.sequence_review import DRAW, PATH, capture
from jstring.review_plan import context_pages, parse, review_rules


def example():
    source = DRAW.replace(b"strip[2] = 5", b"strip[2] = 0")
    plan = parse(Path(__file__).with_suffix(".json").read_bytes())
    return review_rules({PATH:DRAW}, {PATH:source}, [capture(source)],
                        before_records=[capture(DRAW)], plan=plan)


if __name__ == "__main__":
    batch = example()
    print(batch["records"], "records,", batch["queries"], "questions before pairing")
    for raw in context_pages(batch):
        page = json.loads(raw)
        i, = page["group"]["questionIndex"]
        pending = page["context"]["items"]
        print(i, "needs review", len(pending))
