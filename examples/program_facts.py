"""Run python -m examples.program_facts from the project root."""
import json
from pathlib import Path

from jstring import Inspector
from jstring.review import review


def main():
    folder = Path("examples/analysis")
    before = {p.name: p.read_bytes() for p in folder.glob("*.java")}
    after = {**before, "Layout.java": before["Layout.java"].replace(b"base = 4", b"base = 6")}

    selection = Inspector(after).at_position("Layout.java", 8, 16)
    facts = selection["facts"]
    print("wide =", facts["value"]["value"])
    print("Defined on line", facts["symbols"]["symbols"][0]["declaration"]["line"])
    print("Control-flow complexity", facts["control"]["complexity"])
    graph = facts["flow"]
    block = graph["blocks"][facts["control"]["selectedBlock"]]
    print("Live at return", [graph["variables"][i]["name"] for i in block["liveIn"]])

    report = review(before, after)
    print(json.dumps(report["summary"]))
    for item in report["items"]:
        print(".".join(item["after"]["scope"]), item["status"], item["reasons"])


if __name__ == "__main__":
    main()
