"""Generate paired drawing exercises as inert UTF-8 source strings."""

import hashlib
import json


# The two fragments flank the selected expression. Each prefix contains the
# declaration name and, for protection pairs, another change in its context.
_WRAPPERS = {
    "java": ("java", "// {note}\nclass {owner} {{\n    static int {name}() {{ return ", "; }\n}\n"),
    "javascript": ("js", "// {note}\nfunction {name}() {{ return ", "; }\n"),
    "typescript": ("ts", "// {note}\nfunction {name}(): number {{ return ", "; }\n"),
    "tsx": ("tsx", "// {note}\nfunction {name}(): number {{ return ", "; }\n"),
    "arkts": ("ets", "// {note}\nfunction {name}(): number {{ return ", "; }\n"),
    "python": ("py", "# {note}\ndef {name}():\n    return ", "\n"),
    "go": ("go", "package {package}\n\n// {note}\nfunc {name}() int {{ return ", " }\n"),
    "rust": ("rs", "// {note}\nfn {name}() -> i32 {{ return ", "; }\n"),
    "c": ("c", "// {note}\nint {name}(void) {{ return ", "; }\n"),
    "cpp": ("cpp", "// {note}\nint {name}() {{ return ", "; }\n"),
    "sql": ("sql", "-- {note}\nSELECT ", " AS {name}, {column} AS palette;\n"),
}


def _version(language, expression, value, alternate):
    _, left, right = _WRAPPERS[language]
    context = dict(
        note="海景画的浪花" if alternate else "风景画的树叶",
        owner="Seascape" if alternate else "Forest",
        name="waveCount" if alternate else "leafCount",
        package="seascape" if alternate else "forest",
        column=9 if alternate else 3,
    )
    prefix = left.format(**context)
    # Only the SQL suffix is a template. Other suffixes include literal braces.
    suffix = right.format(**context) if language == "sql" else right
    start = len(prefix.encode("utf-8"))
    return {
        "source": prefix + expression + suffix,
        "start": start,
        "end": start + len(expression.encode("utf-8")),
        "value": value,
    }


def _exercise(split, slot, base):
    # Derive both labels from the operands before formatting any source.
    extra = 5 + slot
    delta = (0, 2, 3, 0)[slot % 4]
    if split == "calibration":
        if slot % 2:
            return (
                "difference",
                (f"{base} - {extra}", base - extra),
                (f"{base + 1 + delta} - {extra + 1}", base - extra + delta),
            )
        return (
            "sum",
            (f"{base} + {extra}", base + extra),
            (f"{base - 1} + {extra + 1 + delta}", base + extra + delta),
        )
    if slot % 2:
        return (
            "nested_difference",
            (f"{base} - ({extra} + (8 - 3))", base - extra - 5),
            (f"{base} - ({extra + 1} + (7 - {3 + delta}))", base - extra - 5 + delta),
        )
    return (
        "nested_sum",
        (f"({base} + (9 - 4)) + {extra}", base + extra + 5),
        (f"({base + 1} + (9 - 5)) + {extra + delta}", base + extra + 5 + delta),
    )


def cases():
    """Return independent pairs sorted by stable identifier."""
    pairs = []
    for index, (language, (extension, _, _)) in enumerate(_WRAPPERS.items()):
        for split in ("calibration", "heldout"):
            for slot in range(12):
                protected = slot >= 8
                group = "protection" if protected else "regular"
                family, before, after = _exercise(split, slot, 50 + 5 * index + slot)
                expected = "equal" if before[1] == after[1] else "changed"
                pairs.append({
                    "id": f"surround-{language}-{split}-{group}-{slot:02d}",
                    "language": language,
                    "file": f"drawing.{extension}",
                    "before": _version(language, *before, False),
                    "after": _version(language, *after, protected),
                    "expected": "unpaired" if protected else expected,
                    "family": family,
                    "split": split,
                    "group": group,
                })
    return sorted(pairs, key=lambda pair: pair["id"])


def _digest(rows):
    payload = json.dumps(rows, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256((payload + "\n").encode("utf-8")).hexdigest()


def registration():
    """Hash the full set and its two projections without writing any files."""
    rows = cases()
    inputs, labels = [], []
    for row in rows:
        item = row.copy()
        label = {"id": row["id"], "expected": item.pop("expected")}
        for side in ("before", "after"):
            item[side] = row[side].copy()
            label[side] = item[side].pop("value")
        inputs.append(item)
        labels.append(label)
    return {"cases": _digest(rows), "inputs": _digest(inputs), "labels": _digest(labels)}
