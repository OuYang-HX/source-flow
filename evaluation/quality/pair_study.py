"""Portable proof of report shape and paired cross-checkout measurements."""
import gzip
from pathlib import Path
from tempfile import TemporaryDirectory

from . import pair_cost as cost, pending_study, scaling
from .palette_study import HOSTS
from .replay import _check, _json

ROOT = scaling.HERE / "results" / "pair"
ENGINE = "093c302e7c3aa38e85c6e2e2671761ea60807f110c4bb4647d222a8f62a08c8b"
PRIOR = "14422f4dd39d522f8f32866abbd780a947a7f1780e0d2a7de509b0dfcfa71851"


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
