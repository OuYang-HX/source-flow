"""Classroom NDJSON controls. Run with the reference jstring on PYTHONPATH.

No flags validates the controls. --emit inputs prints the stream, --emit expected
prints reference rows (transport diagnostics are illustrative). --cli PATH checks
a separate installed executable. Only the executable sees the temporary files.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import tempfile

from jstring import Inspector, Request


WINDOWS = (1, 32, 256)
LESSONS = {
    "java": ("Tile.java", "class Tile { int width(){ return 17 + 6; } }"),
    "javascript": ("tile.js", "function width(){ return 17 + 6; }"),
    "typescript": ("tile.ts", "function width(): number { return 17 + 6; }"),
    "tsx": ("tile.tsx", "function width(): number { return 17 + 6; }"),
    "arkts": ("tile.ets", "function width(): number { return 17 + 6; }"),
    "python": ("tile.py", "def width():\n    return 17 + 6\n"
               "def flip(flag):\n    return not flag\ndef add(flag):\n    return flag + 2"),
    "rust": ("tile.rs", "fn width() -> i32 { return 17 + 6; }"),
    "go": ("tile.go", "package tiles\nfunc width() int { return 17 + 6 }"),
    "c": ("tile.c", "int width(void){ return 17 + 6; }"),
    "cpp": ("tile.cpp", "int width(){ return 17 + 6; }"),
    "sql": ("tile.sql", "SELECT 17 + 6;"),
}


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False)


def examples():
    files, rows = {}, []
    for language, (name, lesson) in LESSONS.items():
        prefix = {"python": "#", "sql": "--"}.get(language, "//")
        files[name] = f"{prefix} 色票 🎨\n{lesson}\n".encode()

    def query(name, text, fact, **extra):
        start = files[name].index(text.encode())
        return dict(file=name, start=start, end=start + len(text.encode()),
                    fact=fact, text=text, **extra)

    for fact in ("syntax", "value"):
        for name in files:
            rows.append(encode(query(name, "17 + 6", fact)))
    repeats = rows[11:]
    contract = {"inputs": [{"name": "flag", "nullable": False}]}
    for text in ("not flag", "flag + 2"):
        rows.append(encode(query("tile.py", text, "boolean_outcomes", contract=contract)))
    rows.append(encode(query("tile.py", "17 + 6", "unlisted")))
    rows.extend(repeats[:6])
    rows.append(encode(dict(query("tile.py", "17 + 6", "value"), text="17 + 7")))
    rows.append("{")
    rows.extend(repeats[6:])
    return files, rows


def reference(files, rows):
    """Single calls isolate semantics from windowing, caching and wire handling."""
    inspector = Inspector(files)
    expected, transport = [], set()
    for line, raw in enumerate(rows, 1):
        try:
            item = json.loads(raw)
            text = item.pop("text")
            stale = files[item["file"]][item["start"]:item["end"]] != text.encode()
        except json.JSONDecodeError:
            stale = True
        if stale:
            transport.add(line)
            result = dict(reason="invalid_input", answer=None, diagnostics=[])
        else:
            result = inspector.decide(Request(**item)).to_dict()
        expected.append(dict(line=line, decision=result))
    return expected, transport


def validate(expected, transport):
    reasons = Counter(row["decision"]["reason"] for row in expected)
    if reasons != dict(solved=34, invalid_input=3, unsupported=1) or transport != {32, 33}:
        raise ValueError(f"unexpected reference counts {reasons}, transport {transport}")
    for index, language in enumerate(LESSONS):
        for offset, fact in ((0, "syntax"), (11, "value")):
            answer = expected[index + offset]["decision"]["answer"]
            if answer["language"] != language or not answer["facts"][fact]["complete"]:
                raise ValueError(f"{language} {fact}")
        if answer["facts"]["value"]["value"] != 23:
            raise ValueError(language)
    boolean = expected[22]["decision"]["answer"]["facts"]["boolean_outcomes"]
    if boolean["counts"] != dict(true=1, false=1, null=0):
        raise ValueError("unexpected negation")
    if expected[23]["decision"]["reason"] != "unsupported":
        raise ValueError("addition outside boolean subset")
    return dict(reasons)


def compare(output, expected, transport):
    lines = output.split("\n")
    if lines[-1:] == [""]:
        lines.pop()
    if len(lines) != len(expected):
        raise ValueError(f"received {len(lines)} rows, expected {len(expected)}")
    for raw, target in zip(lines, expected):
        row = json.loads(raw)
        number = target["line"]
        if number in transport:
            # Wire errors have no corresponding Request or prescribed wording.
            diagnostics = row["decision"]["diagnostics"]
            if not isinstance(diagnostics, list) or not all(isinstance(x, str) for x in diagnostics):
                raise ValueError(f"invalid diagnostics at line {number}")
            row["decision"]["diagnostics"] = []
        if encode(row) != encode(target):
            raise ValueError(f"decision mismatch at line {number}")


def check(cli, files, rows, expected, transport):
    executable = str(Path(cli).resolve())
    with tempfile.TemporaryDirectory() as folder:
        for name, source in files.items():
            (Path(folder) / name).write_bytes(source)
        for window in WINDOWS:
            run = subprocess.run(
                [executable, "decide", *files, "--window", str(window)],
                input=("\n".join(rows) + "\n").encode(), cwd=folder,
                stdout=subprocess.PIPE, check=True, timeout=60,
            )
            compare(run.stdout.decode(), expected, transport)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--cli", type=Path)
    mode.add_argument("--emit", choices=("inputs", "expected"))
    args = parser.parse_args()
    files, rows = examples()
    expected, transport = reference(files, rows)
    counts = validate(expected, transport)
    if args.emit:
        print("\n".join(rows if args.emit == "inputs" else map(encode, expected)))
        return
    if args.cli:
        check(args.cli, files, rows, expected, transport)
    print(encode(dict(files=len(files), rows=len(rows), reasons=counts,
                      windows=WINDOWS if args.cli else [])))


if __name__ == "__main__":
    main()
