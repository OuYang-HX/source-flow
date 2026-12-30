"""Replay the independent target panel and export full, source-free public answers."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from . import public_call_binding as public


FROZEN = "d9de2d81f3ab30bb1c88d7d818acfacaa0d379ef6c58fff94ceaf88885f1221e"
PUBLIC = "0f333c08b916deeed7d7b4875f377c0b33cdf0425c64e723ac9930f70c166278"


def encode(data):
    """Use the original UTF-8 representation with LF on every platform."""
    return json.dumps(data, sort_keys=True, indent=2, ensure_ascii=False).encode()


def examples(path=None):
    raw = (path or Path(__file__).with_suffix(".json")).read_bytes()
    rows = json.loads(raw)
    if sha256(encode(rows)).hexdigest() != FROZEN:
        raise ValueError("target panel fingerprint mismatch")
    return rows


def assess(query=public.inspect_file):
    """Keep the original complete answer record, including unknowns."""
    rows = []
    for item in examples():
        answer, = query("palette.py", item["source"], [tuple(item["span"])], "call_binding")
        rows.append(dict(family=item["family"], tag=item["tag"], expected=item["direction"], answer=answer))
    return rows


def grade(item, answer):
    if item["direction"] == "protected":
        if (answer.get("contract") == "unknown" and answer.get("complete") is False
                and answer.get("reasons") and not answer.get("evidence")):
            return "protected"
        return "overclaim"
    if not answer.get("complete"):
        return "unknown"
    if answer.get("contract") != item["direction"]:
        return "wrong-direction"
    if (answer.get("issues") != item["issues"]
            or answer.get("implicit", 0) != item["implicit"]):
        return "wrong-shape"
    return "conditional" if answer.get("assumptions") else "missing-premise"


def _summary(rows):
    totals = Counter()
    for case, row in zip(examples(), rows, strict=True):
        if (row["family"], row["tag"], row["expected"]) != (case["family"], case["tag"], case["direction"]):
            raise ValueError("response order or labels differ from the frozen panel")
        totals[grade(case, row["answer"])] += 1
    return dict(totals)


def full_public(folder, manifest, query=public.inspect_file):
    """Use the pre-registered selection and exact spans without changing lint scoring."""
    index, sources = public.catalog(folder)
    if index != json.loads(manifest.read_bytes()) or public.digest(index) != PUBLIC:
        raise ValueError("public manifest mismatch")
    rows = []
    for record, source in zip(index["files"], sources, strict=True):
        spans = [tuple(site["span"]) for site in record["sites"]]
        answers = query(record["path"] + ".py", source, spans, "call_binding")
        for site, answer in zip(record["sites"], answers, strict=True):
            rows.append(dict(path=record["path"], site=site, answer=answer))
    return rows


def compare(rows, reference):
    if rows != json.loads(reference.read_bytes()):
        raise ValueError("full-response comparison failed")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("freeze", "call_binding", "public"))
    p.add_argument("output", type=Path)
    p.add_argument("--folder", type=Path)
    p.add_argument("--manifest", type=Path)
    p.add_argument("--compare", type=Path, help="require exact JSON equality with another run")
    args = p.parse_args()
    if args.mode == "freeze":
        rows = examples()
        summary = dict(Counter(row["direction"] for row in rows))
    elif args.mode == "call_binding":
        rows = assess()
        summary = _summary(rows)
    else:
        if not args.folder or not args.manifest:
            p.error("public requires --folder and --manifest")
        rows = full_public(args.folder, args.manifest)
        summary = dict(Counter(row["answer"]["contract"] for row in rows))
    payload = encode(rows)
    with args.output.open("xb") as out:
        out.write(payload)
    print(json.dumps(dict(count=len(rows), sha256=sha256(payload).hexdigest(), totals=summary),
                     sort_keys=True))
    if args.compare is not None:
        compare(rows, args.compare)


if __name__ == "__main__":
    main()
