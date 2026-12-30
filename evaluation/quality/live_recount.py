"""Post-measurement cross-check. No engine, adapter or source parser is imported."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
import gzip
import json
from pathlib import Path
import sys


def _require(ok):
    if not ok:
        raise ValueError("inconsistent liveness ledger")


def _read(folder,name):
    body = (folder/name).read_bytes()
    if name.endswith(".gz"):
        body = gzip.decompress(body)
    return json.loads(body)


def _pair(left,right):
    speeds = sorted(x/y for x,y in zip(left,right,strict=True))
    return {"faster":sum(t>1 for t in speeds),"n":24,
            "median":(speeds[11]+speeds[12])/2,"p95":speeds[22]}


def _dist(times):
    ordered = sorted(times)
    _require(len(ordered)==24 and min(ordered)>0)
    return {"n":24,"median":(ordered[11]+ordered[12])/2,"p95":ordered[22]}


def recount(folder):
    """Check all published strata. Add the two adapters' direct paired ratio."""
    folder = Path(folder)
    receipt = _read(folder,"receipt.json")
    for name,expected in receipt["files"].items():
        _require(name==Path(name).name and sha256((folder/name).read_bytes()).hexdigest()==expected)
    arms = receipt["arms"]
    rows = _read(folder,"rounds.json.gz")
    raw = _read(folder,"summary.json")["arms"]
    _require(arms in (["original"],["original","python","rust"]))
    _require(len(rows)==len(arms)*24)
    grid = {}
    for row in rows:
        point = row["arm"],row["round"]
        _require(point not in grid and row["arm"] in arms and 1<=row["round"]<=24)
        entries = row["samples"]+row["controls"]
        _require(sum(z["count"] for z in entries)==281 and len(row["samples"])==36)
        _require(all(x["equal"] is True and x["inputStable"] is True for x in entries))
        grid[point] = row["samples"]
    counts = Counter(r["arm"] for r in rows)
    _require(all(counts[a]==24 and raw[a]["equivalent"] for a in arms))
    result = {"comparisons":len(rows)*281,"rustOverPython":{},"slowerTail":[]}
    groups = ["all","short","medium","long"]
    languages = ["all","python","rust","java","c","go","typescript"]
    for lane in ("public","kernel"):
        for tier in groups:
            for language in languages:
                segment = tier+"/"+language
                for clock in ("wallNs","processNs"):
                    series = {}
                    for a in arms:
                        measurements = []
                        for k in range(1,25):
                            duration = 0
                            for x in grid[a,k]:
                                size,lang = x["key"].split("/")
                                if x["channel"]==lane and tier in ("all",size) and language in ("all",lang):
                                    duration += x[clock]
                            measurements.append(duration)
                        series[a] = measurements
                        cell = raw[a]["times"][lane][segment][clock]
                        _require(_dist(measurements)==cell["time"])
                        ratio = _pair(series["original"],measurements)
                        _require(ratio.pop("faster")==cell["faster"] and ratio==cell["pairedSpeedup"])
                        _require(_dist_deltas(series["original"],measurements)==cell["pairedSavings"])
                    if len(arms)==3:
                        result["rustOverPython"]["/".join([lane,segment,clock])] = _pair(series["python"],series["rust"])
                        for first,second in (("original","python"),("original","rust"),("python","rust")):
                            if clock=="wallNs" and _dist(series[first])["p95"]<_dist(series[second])["p95"]:
                                result["slowerTail"].append(dict(channel=lane,segment=segment,
                                                                  baseline=first,candidate=second))
    return result


def _dist_deltas(x,y):
    deltas = sorted(a-b for a,b in zip(x,y,strict=True))
    return {"n":24,"median":(deltas[11]+deltas[12])/2,"p95":deltas[22]}


if __name__=="__main__":
    print(json.dumps(recount(sys.argv[1]),sort_keys=True,indent=2))

