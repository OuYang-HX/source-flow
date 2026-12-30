"""Replay a fixed Java overload panel against the current in-memory Inspector."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

from . import overload_generator as generator
from . import overload_judge as judge


# One independent teaching-data draw, unrelated to any project inputs.
SEED_HEX = "0a74d2d13d924ea47e04391ecf4a221ba43cd39fecb4c76f6650b4fa661be286"
MANIFEST = "24fb0835b06e0b5feef6353a0483ee02b07c92c281472ca7e714c454f9cdfa56"
_HISTORY = "2e7cbfd8b65f560601e8d7f935071473c24b3532dee884417de9e8fd449e1e00"
_FOLDER = Path(__file__).resolve().parent / "results" / "overload_trial"
_ARMS = ("baseline", "candidate")
_FACT = "inferred_constraints"


def _check(condition, message):
    if not condition:
        raise ValueError(message)


def _verify_bytes(data, expected, label):
    _check(sha256(data).hexdigest() == expected, "overload trial digest mismatch for " + label)


def _text(path):
    # Match the archived UTF-8/LF files even in a CRLF checkout.
    return Path(path).read_text(encoding="utf-8").encode("utf-8")


def _panel():
    rows = generator.suite(bytes.fromhex(SEED_HEX))
    raw = b"".join(map(generator.encoded, rows))
    _verify_bytes(raw, MANIFEST, "questions and labels")
    return rows, raw


def manifest() -> bytes:
    """Canonical JSON Lines including synthetic inputs, positions and labels."""
    return _panel()[1]


def _report(rows, answers):
    _check(set(answers) == {row["id"] for row in rows}, "missing or extra answers")
    return dict(manifestSha256=MANIFEST, answers=answers, score=judge.summarize(rows, answers))


def run(*, reverse=False) -> dict:
    """Query today's engine. No archived result or engine fingerprint is needed."""
    from jstring import Inspector

    rows, _ = _panel()
    answers = {}
    for row in reversed(rows) if reverse else rows:
        position = row["at"]
        span = position["byteOffset"]
        try:
            view = Inspector(row["files"])
            answer = view.at(position["file"], span["start"], span["end"], facts=_FACT)["facts"][_FACT]
        except Exception as exc:
            # The original trial counted exceptions and did not persist messages.
            answer = {"error": type(exc).__name__}
        answers[row["id"]] = answer
    return _report(rows, dict(sorted(answers.items())))


def _metadata():
    raw = _text(_FOLDER / "history.json")
    _verify_bytes(raw, _HISTORY, "historical summary")
    info = json.loads(raw)
    _check(info["manifestSha256"] == MANIFEST, "different historical inventory")
    return info


def _read(arm, info, rows):
    if arm not in _ARMS:
        raise ValueError("choose baseline or candidate")
    meta = info[arm]
    packed = (_FOLDER / (arm + ".jsonl.gz")).read_bytes()
    _verify_bytes(packed, meta["gzipSha256"], arm + " archive")
    raw = gzip.decompress(packed)
    _verify_bytes(raw, meta["streamSha256"], arm + " first responses")
    pairs = [json.loads(line) for line in raw.splitlines()]
    _check([key for key, _ in pairs] == [row["id"] for row in rows], "changed first response order")
    report = _report(rows, dict(sorted(pairs)))
    _verify_bytes(generator.encoded(report["answers"]), meta["answerHash"], arm + " answer map")
    _verify_bytes(generator.encoded(report["score"]), meta["scoreHash"], arm + " rescored answers")
    _check(report["score"]["totals"] == meta["totals"], "different historical totals")
    return report


def history(arm: str) -> dict:
    """Recover all first responses and recompute all scores without an engine."""
    return _read(arm, _metadata(), _panel()[0])


def _paired(rows, old, new):
    changes = {}
    absent = Counter()
    for metric in ("strict", "retained", "linked", "storage", "exactReturn", "returnPosition", "overstrong"):
        tally = Counter()
        for row in rows:
            typed = row["group"] == "typed"
            if metric == "retained" and typed:
                continue
            if metric not in ("strict", "retained", "overstrong") and not typed:
                continue
            key = row["id"]
            a, b = (item["score"]["details"][key]["metrics"] for item in (old, new))
            x, y = a.get(metric, 0), b.get(metric, 0)
            tally["same" if x == y else "gain" if y > x else "loss"] += 1
            if metric == "returnPosition" and not y:
                steps = new["answers"][key].get("evidence", [])
                absent["hasOtherReturn" if any(p["role"] == "return" for p in steps) else "noReturn"] += 1
                absent["wasLinked" if a.get("linked") else "wasUnresolved"] += 1
        changes[metric] = dict(tally)
    return changes, dict(absent)


def verify() -> dict:
    """Verify the reversible source copy, both first responses and paired outcomes."""
    info = _metadata()
    _verify_bytes(bytes.fromhex(SEED_HEX), info["seedSha256"], "draw")
    original = _text(generator.__file__).replace(b"# archived: ", b"")
    _verify_bytes(original, info["generatorSha256"], "original generator")
    _verify_bytes(_text(judge.__file__), info["judgeSha256"], "original judge")
    rows, _ = _panel()
    judge.selfcheck(rows)
    earlier, later = (_read(arm, info, rows) for arm in _ARMS)
    changes, absent = _paired(rows, earlier, later)
    _check(changes == info["paired"] and absent == info["returnAbsent"], "different paired decisions")
    return info


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--manifest", action="store_true", help="emit the archived questions and labels")
    mode.add_argument("--verify", action="store_true", help="check both historical arms and show their summary")
    mode.add_argument("--history", choices=_ARMS, help="rescore historical answers")
    mode.add_argument("--reverse", action="store_true", help="query the current engine in reverse order")
    args = cli.parse_args()
    if args.manifest:
        sys.stdout.buffer.write(manifest())
        return
    if args.verify:
        report = verify()
    elif args.history:
        report = history(args.history)
    else:
        report = run(reverse=args.reverse)
    sys.stdout.buffer.write(generator.encoded(report))


if __name__ == "__main__":
    main()
