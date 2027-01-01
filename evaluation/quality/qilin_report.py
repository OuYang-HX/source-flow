"""Audit the paired Java trial offline, optionally replay a local source checkout."""
import argparse
from collections import Counter
from pathlib import Path

from . import qilin_trials as trial
from .replay import _check, _json
from .scaling import read

ENGINE = "d848212ae638acf0b79927b89d0e48648717d785616f360d78f07ba0e5ebb436"
RECORD = "2f44a7df24313435f3e28ddfce3e1d32b86b025c3373c905901144230b7f76c2"


def summary(score):
    out = {}
    for key in ("calibration", "heldout", "all"):
        def counts(name):
            groups = [score[key]] if key != "all" else [score["calibration"], score["heldout"]]
            return sum((g[name] for g in groups), Counter())

        group = out[key] = {}
        for mode in ("combined", "observed"):
            row = counts(mode)
            group[mode] = dict(agree=row["alias-alias"]+row["distinct-distinct"],
                               aliasAsDistinct=row["alias-distinct"], distinctAsAlias=row["distinct-alias"],
                               unknown=row["alias-unknown"]+row["distinct-unknown"])
        group["changes"] = dict(counts("changes"))
    return out


def verify(current=None):
    times = {}
    for host in ("linux", "windows"):
        packet = read(trial.ROOT/(host+".json"))
        ms = times[host] = packet.pop("timesNs")
        _check(ms.keys()=={"baseline", "candidate"} and all(type(x) is int and x>0 for x in ms.values()),
               "unrecorded timing")
        _check(packet["phase"]=="all" and packet["engine"]==ENGINE and
               trial.atlas._hash(packet)==RECORD, "collected observations changed")
    score = trial.score(packet)
    for data in packet["answers"].values():
        answer = data["candidate"]
        _check(answer["reason"] in {"solved","unsupported","exhausted"} and
               (answer["reason"]=="solved")==(answer["relation"]!="unknown")==(answer.get("visits",0)>0),
               "partial or missing visit evidence")
    counts = Counter(r["candidate"]["reason"] for r in packet["answers"].values())
    if current is not None:
        _check(current["phase"]=="all" and current["registration"]==packet["registration"] and
               current["answers"]==packet["answers"] and current["lessons"]==packet["lessons"],
               "different observation replay")
    return dict(results=summary(score),decisions=counts,lessons=score["lessons"],timesNs=times)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path, nargs="?")
    args = p.parse_args()
    replay = trial.capture(args.source,phase="all",fresh=True) if args.source else None
    print(_json(verify(replay)).decode())
