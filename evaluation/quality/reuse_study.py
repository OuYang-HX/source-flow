"""Portable proof of report shape and paired cross-checkout measurements."""
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import binding_cost, pair_cost as cost, pending_study, scaling
from .palette_study import HOSTS
from .replay import _check, _json

ROOT = scaling.HERE / "results" / "reuse"
ENGINE = "59c0535373c90a213000edad8d15ca4c1851cde53150bc32eba854d786bebca4"
PRIOR = "eb61135e3b0d9246b1361da83398dd4c02fdb20599b385b05de74aa96ceb1539"


def observations(folder=ROOT, *, rerun=False):
    expected = pending_study.observations(rerun=rerun)
    _check(_json(expected) == (folder / "panels.json").read_bytes(), "different reports or contexts")
    return expected


def timings(folder=ROOT):
    results, checked = {}, None
    with TemporaryDirectory() as scratch:
        for host in HOSTS:
            path = Path(scratch) / (host + ".json")
            path.write_bytes(gzip.decompress((folder / (host + ".json.gz")).read_bytes()))
            row = cost.summarize(path, PRIOR, ENGINE)
            signatures = {k: (s["methods"], s["report"], s["pages"]) for k, s in row["groups"].items()}
            if checked is None:
                checked = signatures
            _check(signatures == checked, "changed reports or pages across platforms")
            results[host] = row
    _check(_json(results) == (folder / "timings.json").read_bytes(), "different summary")
    return results


def bindings(folder=ROOT):
    results, checked = {}, None
    with TemporaryDirectory() as scratch:
        for host in HOSTS:
            path = Path(scratch) / (host + "-bindings.json")
            path.write_bytes(gzip.decompress((folder / (path.name + ".gz")).read_bytes()))
            row = binding_cost.summarize(path, PRIOR, ENGINE)
            signatures = row["work"], _json(json.loads(path.read_bytes())["outputs"])
            if checked is None:
                checked = signatures
            _check(signatures == checked, "changed inputs or Java projections across platforms")
            results[host] = row
    _check(_json(results) == (folder / "bindings.json").read_bytes(), "different projection summary")
    return results
