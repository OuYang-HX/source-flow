"""A source-only change of a Java layout helper. Run python -m examples.interproc_review."""
from pathlib import Path

from jstring import Inspector
from jstring.review import review


def main():
    folder = Path(__file__).parent / "interproc"
    files = {name: (folder / name).read_bytes() for name in ("Panel.java", "Layout.java")}
    inspector = Inspector(files)
    calls = inspector.at_position("Panel.java", 9, 16, unit=True, facts="interproc")["facts"]["interproc"]
    roles = inspector.at_position("Layout.java", 4, 16, unit=True, facts="parameters")["facts"]["parameters"]
    print("Computed width", calls["value"][0])
    for key in ("valueParameters", "conditionParameters", "unusedParameters"):
        print(key, roles[key])

    # Only the helper changes. The direct caller and its mutation stay byte-identical.
    changed = {**files, "Layout.java": files["Layout.java"].replace(b"return primary;", b"return new Row();")}
    report = review(files, changed, facts="aliases")
    for item in report["items"]:
        name = ".".join(item["after"]["scope"])
        print(name, item["status"])
        if name == "Panel.preview":
            for version in ("before", "after"):
                aliases = item[version]["facts"]["aliases"]
                mutation, = aliases["mutations"]
                print(" ", version, "resize affects", [aliases["variables"][i]["name"]
                                                       for i in mutation["affected"]])


if __name__ == "__main__":
    main()
