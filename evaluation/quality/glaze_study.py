"""Portable proof of report shape and paired cross-checkout measurements."""
import gzip
from pathlib import Path
from tempfile import TemporaryDirectory

from . import glaze_cost as cost, pending_study, scaling
from .palette_study import HOSTS
from .replay import _check, _json

ROOT = scaling.HERE / "results" / "glaze"
ENGINE = "884dfc7100f80c7b9f25b529c80d7b8944c7c1ce59afc5a37a3ee696f169d161"
PRIOR = "a1218dbc39e608c8a5039c52bcee54f675d1cdc28bd09739045ce1cc05d0c6fb"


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
            signatures = row["work"], row["outputs"]
            if checked is None:
                checked = signatures
            _check(signatures == checked, "changed reports or pages across platforms")
            results[host] = row
    _check(_json(results) == (folder / "timings.json").read_bytes(), "different summary")
    return results
