"""Keep the fixed #111 replay. Change only the two opt-in fact names."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
from unittest.mock import patch

from jstring import Inspector
from . import integer_replay
from .replay import _json


class _PartitionInspector(Inspector):
    def _extended(self, key, file, node, unit):
        if key in ("state", "constraints"):
            key = "partition_"+key
        return super()._extended(key, file, node, unit)


def run(juliet_zip, ast_grep, out):
    with patch.object(integer_replay, "_IntegerInspector", _PartitionInspector):
        return integer_replay.run(juliet_zip, ast_grep, out)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--juliet", type=Path, required=True)
    cli.add_argument("--ast-grep", default=os.environ.get("AST_GREP", "ast-grep"))
    cli.add_argument("--out", required=True, type=Path)
    cli.add_argument("--base", required=True, type=Path)
    args = cli.parse_args()
    print(_json(run(args.juliet, args.ast_grep, args.out)).decode().strip())
    result = integer_replay.compare(args.base, args.out)
    (args.out/"paired.json").write_bytes(_json(result))
    for name, panel in result["profiles"].items():
        print(name, panel["total"], panel["lostOverlapLines"])
