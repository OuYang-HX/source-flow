"""Read-only offline audit of registration, scorer, test controls and measured evidence."""
import json
from pathlib import Path
from register import HERE, encoded, expected, sets, sha
from score import check, score


def manifest(name):
    for line in (HERE/name).read_text().splitlines():
        digest, relative=line.split("  ",1)
        path=(HERE/relative).resolve()
        check(path.is_relative_to(HERE) and path.is_file(),"unsafe audit path")
        check(sha(path.read_bytes())==digest, "changed "+relative)


def verify():
    manifest("protocols/FROZEN")
    manifest("protocols/CANDIDATE")
    manifest("SHA256SUMS")
    data=sets()
    controls=dict(sources=[[f,b.decode()] for f,b in sorted(data["controls"].items())],
                  truth=expected(data)["controls"])
    check((HERE/"tests/controls.json").read_bytes()==encoded(controls), "different controls")
    summary=score(HERE/"evidence/first")
    check(summary==json.loads((HERE/"evidence/summary.json").read_bytes()),"changed summary")
    check(summary["ok"], "first run discrepancies")
    print("Verified the registration and all recorded responses.")
    print("files | matches | single-tree (median / p95 ms) | hit reparse | savings")
    for size in ("2","20","100","500"):
        w=summary["workloads"][size]
        t=summary["elapsedNs"][size]["both"]
        def pair(k):
            return f"{t[k]['median']/1e6:.3f} / {t[k]['p95']/1e6:.3f}"
        saving=1-t["single"]["median"]/t["double-hit"]["median"]
        print(f"{size} | {w['matches']} | {pair('single')} | {pair('double-hit')} | {saving:.1%}")


if __name__=="__main__":
    verify()
