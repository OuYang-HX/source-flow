"""Check selected repository paths against local experiment receipts, or pass --all."""

import argparse
import hashlib
import json
from pathlib import Path, PureWindowsPath
import re


ROOT = Path(__file__).resolve().parents[1]


def _relative(name):
    path = Path(name)
    if (not path.parts or path.anchor or PureWindowsPath(name).anchor
            or ".." in path.parts or "\\" in name or "\0" in name):
        raise ValueError("invalid path")
    return path.as_posix()


def _inside(root, path):
    target = path.resolve()
    if not target.is_relative_to(root):
        raise ValueError("outside repository")
    return target


def _index(root):
    results = _inside(root, root / "evaluation/quality/results")
    index = {}
    for directory in sorted(results.iterdir()):
        if not _inside(root, directory).is_dir():
            continue
        receipt = directory / "verification.json"
        if not receipt.exists() and not receipt.is_symlink():
            continue
        data = json.loads(_inside(root, receipt).read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("experiments", {}), dict):
            raise ValueError("invalid receipt")
        # Earlier receipts may pin only result files, which are outside this check.
        for name, digest in data.get("experiments", {}).items():
            path = _relative(name)
            if not isinstance(digest, str) or not re.fullmatch("[a-fA-F0-9]{64}", digest):
                raise ValueError("invalid digest")
            index.setdefault(path, []).append((directory.name, digest.lower()))
    if not index:
        raise ValueError("empty experiment index")
    return index


def check(root, paths=None):
    root = root.resolve()
    index = _index(root)
    selected = set(index)
    if paths is not None:
        selected.intersection_update(_relative(name) for name in paths)
    samples = []
    failed = 0
    for name in sorted(selected):
        try:
            target = _inside(root, root / name)
            if not target.is_file():
                raise FileNotFoundError
            with target.open("rb") as stream:
                actual = hashlib.file_digest(stream, "sha256").hexdigest()
            reason = "digest"
        except (OSError, RuntimeError, ValueError) as error:
            actual = None
            reason = type(error).__name__
        receipts = sorted({label for label, digest in index[name] if digest != actual})
        if receipts:
            failed += 1
            if len(samples) < 5:
                samples.append({"path": name, "receipts": receipts, "reason": reason})
    return {"checked": len(selected), "failed": failed, "samples": samples}


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError("invalid arguments")


def main(argv=None, root=ROOT):
    parser = _Parser(description=__doc__)
    parser.add_argument("--all", action="store_true")
    parser.add_argument("paths", nargs="*")
    try:
        args = parser.parse_args(argv)
        if args.all == bool(args.paths):
            raise ValueError("provide paths or --all")
        result = check(root, None if args.all else args.paths)
    except (OSError, RuntimeError, ValueError) as error:
        print(json.dumps({"error": type(error).__name__}))
        return 2
    print(json.dumps(result, separators=(",", ":")))
    return int(bool(result["failed"]))


if __name__ == "__main__":
    raise SystemExit(main())
