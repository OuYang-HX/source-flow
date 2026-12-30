"""Expose two opt-in facts to the original storage oracle without changing its grader."""
from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path

from . import storage_oracle as oracle


class Rename:
    """No labels, truth data, grade, or query identifiers enter the view."""
    def __init__(self, sources):
        from jstring import Inspector
        self.view = Inspector(sources)

    def at(self, file, start, end, *, facts):
        oracle._check(facts == "state,constraints", "unexpected observation")
        answer = self.view.at(file, start, end, facts="integer_state,integer_constraints")
        if not isinstance(answer.get("facts"), dict):
            return answer
        names = {"integer_state": "state", "integer_constraints": "constraints"}
        renamed = {names.get(k, k): v for k, v in answer["facts"].items()}
        oracle._check(len(renamed) == len(answer["facts"]), "colliding fact names")
        return dict(answer, facts=renamed)


def predict(queries, split, *, reverse=False, baseline=False):
    import jstring
    directory = Path(jstring.__file__).resolve().parent
    if baseline:
        return oracle.predict(queries, split, directory.parent, baseline=True, reverse=reverse)
    oracle._check_split(split, queries)
    engine = oracle._engine(directory)
    elapsed = defaultdict(list)
    rows = [oracle._observe(Rename, q, elapsed) for q in (queries[::-1] if reverse else queries)]
    rows.sort(key=lambda r: r["id"])
    oracle._check(engine == oracle._engine(directory), "changed analysis sources")
    return dict(split=split, queriesSha256=oracle._digest(queries), engineSha256=engine, reverse=reverse,
                observationsSha256=oracle._digest(rows), times={k: oracle._time(v) for k, v in elapsed.items()},
                rows=rows)


if __name__ == "__main__":
    import json
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("split", choices=tuple(oracle.FROZEN))
    cli.add_argument("queries", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--baseline", action="store_true")
    cli.add_argument("--reverse", action="store_true")
    args = cli.parse_args()
    response = predict(json.loads(args.queries.read_bytes()), args.split,
                       reverse=args.reverse, baseline=args.baseline)
    oracle._save(args.out, response)
    print(response["observationsSha256"])
