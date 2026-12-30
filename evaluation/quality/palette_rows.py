"""Frozen palette rows. Values are chosen before rendering the text."""
from hashlib import sha256
import json
from pathlib import Path


def frozen() -> list[dict]:
    rows = []

    def add(body, values, keyword="SELECT"):
        key = f"palette_{len(rows) + 1:02d}"
        text = f"{keyword} {body};"
        rows.append(dict(id=key, language="sql", file=f"{key}.sql",
                         source=text, start=0, end=len(text[:-1].encode("utf-8")),
                         group="regular" if values is not None else "protection",
                         truth=values))

    for count in range(12):
        for variant, declared in enumerate((count, count + 1, max(0, count - 1))):
            # Zero trailing columns cannot have a smaller declaration.
            if count == 0 and variant == 2:
                declared = 30
            colors = [(count * 5 + variant * 3 + i * 7) % 31 for i in range(count)]
            values = [declared, *colors]
            separator = (", ", ",\n", ",")[(count + variant) % 3]
            keyword = ("SELECT", "select", "Select")[variant]
            add(separator.join(map(str, values)), values, keyword)

    for body in ("1, 7 AS hue", "1, '青'", "1, 6 + 2", "DISTINCT 1, 4",
                 "1, NULL", "1, 2.5", "1, -3", "1, (8)"):
        add(body, None)
    return rows


def registration() -> dict:
    """Hash compact UTF-8 JSON arrays in frozen order, without a final newline."""
    def digest(items):
        data = json.dumps(items, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return sha256(data.encode("utf-8")).hexdigest()

    rows = frozen()
    return {
        "generator_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "inputs_sha256": digest([{k: row[k] for k in ("id", "language", "file", "source")}
                                 for row in rows]),
        "labels_sha256": digest([{k: row[k] for k in ("id", "start", "end", "group", "truth")}
                                 for row in rows]),
    }
