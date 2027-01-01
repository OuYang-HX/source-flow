"""Second delta on the same 105 registered endpoints and cached outer statement positions."""
import argparse
import json
from pathlib import Path

from . import lineage_delta as prior
from .replay import _check
from .scaling import HERE, read

ROOT = HERE / "results" / "lineage_windows"
# Keep the previous comparison intact, including its original mismatch.
PREVIOUS = prior.ROOT


def observations(folder=ROOT):
    prior.observations(PREVIOUS)
    prior.observations(folder)
    packet = prior.seed()
    previous = read(PREVIOUS / "answers.json")
    now = read(folder / "answers.json")
    result = prior.compare(dict(packet, answers=previous), now)
    changed = [key for key, item in previous.items() if item["status"] == "solved" and item != now[key]]
    return dict(result, changedSolved=changed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--verify", type=Path, default=ROOT)
    args = parser.parse_args()
    if args.capture:
        _check(args.fixtures, "expected the registered public fixtures")
        prior.capture(args.fixtures, args.capture)
    print(json.dumps(observations(args.capture or args.verify), sort_keys=True))
