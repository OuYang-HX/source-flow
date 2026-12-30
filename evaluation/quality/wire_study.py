"""Validate all measurements against registered byte streams and classroom examples."""
import gzip
import json

from . import decide_examples as examples, scaling, wire_cost as cost
from .palette_study import HOSTS
from .replay import _check, _json

ROOT = scaling.HERE / "results" / "wire"
PRIOR = "c2fb5c1c5cad19cab7f5ab8456f43e8c0dad8f8b6cc3b170447ce02ead8a7c86"
ENGINE = "c94944a0e8fe5a1fede1bdcf1dfc3049569fae580bae90d3c9038414f2fd23a9"


def observations(folder=ROOT):
    expected, bad = examples.reference(*examples.examples())
    reasons = examples.validate(expected, bad)
    checks = dict(engine=ENGINE, rows=len(expected), reasons=reasons)
    _check((folder / "checks.json").read_bytes() == _json(checks), "changed split or outcomes")
    return checks


def timings(folder=ROOT):
    results = {}
    for host in HOSTS:
        packet = json.loads(gzip.decompress((folder / (host + ".json.gz")).read_bytes()))
        result = cost.summarize(packet, ENGINE)
        if results:
            _check(next(iter(results.values()))["controls"] == result["controls"],
                   "different CLI inputs or output digests across platforms")
        results[host] = result
    _check((folder / "timings.json").read_bytes() == _json(results), "changed CLI times")
    return results
