"""Verify the original declaration, arithmetic labels, measurements and both query orders offline."""
from collections import Counter
from hashlib import sha256
import gzip
import json
from pathlib import Path

from evaluation.quality import predicate_transfer as tables
from .registration.register import inventory


ROOT = Path(__file__).resolve().parent
REGISTRATION = "1dd9c4616e3352cddfe39b10a43ad55c30c9ebb1fd5f852be947af3272d9ceb2"
ENGINE = "aa54cb77aaf3309c4d4dad389d97ccdd45418a6f28ad4c189cdd52b7374b6f9b"


def same(actual, recorded, subject):
    if tables.encode(actual) != tables.encode(recorded):
        raise ValueError("mismatch in " + subject)


def check_preregistration():
    lock = ROOT / "registration" / "locked.sha256"
    same(sha256(lock.read_bytes()).hexdigest(), REGISTRATION, "preregistration")
    for line in lock.read_text(encoding="ascii").splitlines():
        expected, name = line.split("  ")
        if name.startswith("private/"):
            path = lock.parent / Path(name).name
        else:
            path = ROOT.parents[3] / name
        raw = path.read_bytes()
        if name in {"private/register.py", "evaluation/quality/predicate_transfer.md"}:
            # The source copy drops the original extra blank line at EOF.
            original = gzip.decompress((lock.parent / (path.name+".gz")).read_bytes())
            same(raw + b"\n" == original, True, "original bytes "+name)
            raw = original
        same(sha256(raw).hexdigest(), expected, name)


def digest_group(rows, record):
    scores = record["scores"]
    policies, labels, verdicts = {}, Counter(), Counter()
    for row in rows:
        for ctx in row["contexts"]:
            outcome = scores["details"][ctx["id"]]["outcome"]
            policies.setdefault(ctx["policy"], Counter())[outcome] += 1
            if ctx["expected"] is not None:
                labels.update(ctx["expected"]["counts"])
                verdicts[ctx["expected"]["verdict"]] += 1
    return dict(scenes=len(rows), manifest=tables.digest(rows), counts=scores["counts"],
                pointLabels=labels, policyResults=policies, byLanguage=scores["languages"],
                verdicts=verdicts)


def measurement(group, reverse, name, ids, history):
    path = ROOT / name
    zipped = path.read_bytes()
    raw = gzip.decompress(zipped)
    record = tables.rescore(path)
    same(tables.encode(record) == raw, True, name)
    same(record["engine"], ENGINE, name)
    same(record["group"], group, name)
    same(record["reverse"], reverse, name)
    same(record["changes"], {}, name)
    for key in ("answers", "ns"):
        same(sorted(record[key]), ids, name)
    clock = record["ns"]
    cold = tables._stats(t["firstNs"] for t in clock.values() if t["newView"])
    sibling = tables._stats(t["firstNs"] for t in clock.values() if not t["newView"])
    warm = tables._stats(t["warmNs"] for t in clock.values())
    same([cold, sibling, warm], [record["coldNs"], record["siblingNs"], record["repeatNs"]], name)
    summary = dict(group=group, reverse=reverse, rawSha256=sha256(raw).hexdigest(),
                   compressedSha256=sha256(zipped).hexdigest(), answerDigest=record["answerDigest"],
                   changes=len(record["changes"]), coldNs=cold, siblingNs=sibling, repeatNs=warm)
    same(summary, history["measurements"][name], name)
    return record


def main():
    check_preregistration()
    history = json.loads((ROOT / "history.json").read_bytes())
    same(history["registration"], REGISTRATION, "registration")
    same(history["engine"], ENGINE, "engine")
    same(history["scoreSha256"], sha256(Path(tables.__file__).read_bytes()).hexdigest(), "score code")
    same(sorted(history["groups"]), sorted(tables.DIGEST), "group list")
    seen = []
    for group in tables.DIGEST:
        rows = tables.panel(group)
        same(rows, inventory(group), group + " reference labels")
        ids = sorted(ctx["id"] for row in rows for ctx in row["contexts"])
        pair = []
        for order in ("forward", "reverse"):
            name = f"{group}-{order}.json.gz"
            seen.append(name)
            item = measurement(group, order == "reverse", name, ids, history)
            same(digest_group(rows, item), history["groups"][group], name)
            pair.append(item)
        for key in ("answers", "scores"):
            same(pair[0][key], pair[1][key], group + " order comparison")
        print(group, pair[0]["answerDigest"], json.dumps(pair[0]["scores"]["counts"], sort_keys=True))
    same(sorted(seen), sorted(history["measurements"]), "measurement list")


if __name__ == "__main__":
    main()
