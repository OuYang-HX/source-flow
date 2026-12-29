"""Require identical semantic ledgers from two complete, trusted replays."""
from hashlib import sha256
import json

from .replay import _check, _json

PANELS = ("proof", "advanced", "contextual", "lexical", "structural", "portable")


def _read(panel):
    summary = json.loads((panel / "summary.json").read_bytes())
    files = summary["evidence"]
    _check(isinstance(files, dict) and files, "no evidence")
    for name, expected in files.items():
        _check(type(name) is str and not any(x in name for x in ("\\", ":"))
               and all(part not in {"", ".", ".."} for part in name.split("/"))
               and (panel/name).resolve().is_relative_to(panel.resolve()),
               "unexpected evidence name")
        _check(sha256((panel/name).read_bytes()).hexdigest() == expected, "evidence content changed")
    return summary["engineSha256"], files


def compare(before, after):
    """Pass ordered sequences of replay directories in PANELS order."""
    left, right, result = set(), set(), {}
    for key, a, b in zip(PANELS, before, after, strict=True):
        first, old = _read(a)
        last, new = _read(b)
        left.add(first)
        right.add(last)
        _check(old == new, f"different observations in {key}")
        result[key] = new
    _check(len(left) == len(right) == 1 and left != right, "expected two distinct engine snapshots")
    return dict(before=left.pop(), after=right.pop(), files=sum(map(len, result.values())), evidence=result)


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("--before", "--after"):
        cli.add_argument(name, nargs=len(PANELS), required=True, type=Path, metavar=PANELS)
    args = cli.parse_args()
    print(_json(compare(args.before, args.after)).decode().rstrip())
