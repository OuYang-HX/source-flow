"""Paired 0.41 source-only query costs. Output is one new JSON file.

One locator pass per panel and pair, outside both arms. Cold includes Inspector
construction. Repeat uses the same requests on the same inspectors. Neither
phase includes request preparation, serialization or result checks. These are
in-process costs, with no claim of a cold filesystem or process.
"""
from collections import Counter
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
import platform
from statistics import median
import subprocess
from time import perf_counter_ns

from jstring import Inspector, Request
from evaluation.cwe.replay import engine_digest
from . import condition_cases, lesson_probe as probe
from .replay import _check, _json

FACTS = (probe.BEFORE, probe.AFTER)
PANELS = {"lessonJava": ("java", 34, 98), "boardJava": ("java", 21, 37),
          "boardPython": ("python", 21, 37)}
# Independent lesson_probe.locate and lesson_probe.decide snapshots, in FACTS order.
# Digests cover all replies, including every abstention and both outcome modes.
SNAPSHOTS = {
    "lessonJava": (
        "63108e0b8e8ab7af9a8e5ee5b80c1db8ca4727549cee731b2b8ff3530c467222",
        "bd7762d3f06c6a348b76dc1c7f16122e54b6db4394adb90f04289fd03452aab7",
        "c2d7aa75b3e214483489049f9007059360852e35e7df27c25f84ba906d149911"),
    "boardJava": (
        "5646f1e915d1f7a7f19e147a26e643bb0bf2648f4e09791e7da962f404e973ac",
        "3088eee03f754c8fece8a2a6c1088959a829cd13e5c7e2bc46844a32bac87c85",
        "806000b7963f3c9bd47ad3d1a066d574409cf48c11cb5bbf09f172375cb560ad"),
    "boardPython": (
        "d01052fb9b64af18c4486fe75a92d89c0987d561e01036c4d6edec404c4684c6",
        "d0ff08405388ae302692f141848351a445715496a702ffaa46ddc8cfa87d63e3",
        "a9c1d713c85e4b882dce010fe923b076216eb1372c236cf8daed966ab8321762"),
}
BOARD = "ec768b5bc71319dac667028fe723cf94cf6164d4fad3969d2a919c8361f02efc"
RULES = {"java": "bba687979e92638ac52d9a76cd49c5e276761684900d5884a7c428de977a35ba",
         "python": "ae4b053a5abd4f64e5db83d6fa6fe1e7d1dfbdf74deed8d92b889efd02dc86a6"}
SG = "ast-grep 0.51.4"
ENGINE = "55ffcc53cbc5cc112b12929a21665465f2ceb022ca90d7a170e3d99e1af348d8"


def _hash(value):
    return sha256(_json(value)).hexdigest()


def _metadata():
    return dict(protocol="assertion-cost-41-v1", clock="perf_counter_ns",
                engine=ENGINE, archive=probe.lesson_groups.SHA256,
                registration=probe.REGISTERED, board=BOARD, rules=RULES, locator=SG)


def _runtime():
    return dict(system=platform.system(), machine=platform.machine(), python=platform.python_version(),
                **{k: version(k) for k in ("tree-sitter", "tree-sitter-java", "tree-sitter-python")})


def _inputs(archive):
    for lang, expected in RULES.items():
        _check(probe.digest(probe.HERE / "assertions" / (lang + ".yml")) == expected, "changed rule")
    cases = condition_cases.frozen()
    registration = (json.dumps(cases, ensure_ascii=False, indent=2) + "\n").encode()
    _check(sha256(registration).hexdigest() == BOARD, "changed board")
    return {panel: probe.sources(archive) if panel == "lessonJava" else
            {c["id"]: c["source"].encode() for c in cases if c["language"] == lang}
            for panel, (lang, _, _) in PANELS.items()}


def _arm(texts, locations, fact):
    jobs = {}
    for key, source in texts.items():
        file = locations[key]["file"]
        jobs[key] = ({file: source}, [Request(file, *p, fact=fact) for p in locations[key]["assertions"]])
    start = perf_counter_ns()
    views = {key: Inspector(files) for key, (files, _) in jobs.items()}
    first = {key: views[key].decide_many(req) for key, (_, req) in jobs.items()}
    mid = perf_counter_ns()
    second = {key: views[key].decide_many(req) for key, (_, req) in jobs.items()}
    end = perf_counter_ns()

    def replies(batch):
        return {k: [item.to_dict() for item in items] for k, items in batch.items()}

    cold, repeat = replies(first), replies(second)
    reasons = Counter(r["reason"] for items in cold.values() for r in items)
    return dict(fact=fact, coldNs=mid-start, repeatNs=end-mid, reasons=dict(reasons),
                coldSha256=_hash(cold), repeatSha256=_hash(repeat))


def _order(pair):
    return FACTS[::-1] if pair % 2 else FACTS


def _integer(n):
    _check(type(n) is int and 0 < n < 2**63, "expected positive integer")


def measure(out: Path, *, binary, archive: Path, pairs=24):
    _integer(pairs)
    _check(not out.exists(), "output already exists")
    if Path(binary).is_file():
        binary = Path(binary).resolve()
    actual = subprocess.check_output([str(binary), "--version"], timeout=10).decode().strip()
    _check(actual == SG, "unexpected locator version")
    _check(engine_digest() == ENGINE, "timing protocol requires the frozen engine")
    inputs = _inputs(archive)
    rows = []
    for pair in range(pairs):
        for panel, texts in inputs.items():
            start = perf_counter_ns()
            locations = probe.locate(binary, PANELS[panel][0], texts)
            elapsed = perf_counter_ns() - start
            arms = [_arm(texts, locations, fact) for fact in _order(pair)]
            rows.append(dict(pair=pair, panel=panel, locateNs=elapsed, anchorsSha256=_hash(locations),
                             files=len(texts), sites=sum(len(r["assertions"]) for r in locations.values()),
                             arms=arms))
    _check(engine_digest() == ENGINE, "engine changed")
    data = dict(meta=_metadata(), runtime=_runtime(), pairs=pairs, rows=rows)
    result = _validate(data)
    with out.open("xb") as stream:
        stream.write(_json(dict(data=data, sha256=_hash(data))))
    return result


def _reasons(panel, fact):
    if panel == "lessonJava":
        return {"indeterminate": 98} if fact == probe.BEFORE else {"unsupported": 86, "solved": 12}
    return {"solved": 37}


def _validate(data):
    _check(set(data) == {"meta", "runtime", "pairs", "rows"} and data["meta"] == _metadata(),
           "unexpected protocol or inputs")
    runtime = data["runtime"]
    _check(set(runtime) == set(_runtime()) and all(isinstance(x, str) and 0 < len(x) <= 64
           and all(c.isascii() and (c.isalnum() or c in "._+-") for c in x) for x in runtime.values()),
           "invalid runtime")
    pairs, rows = data["pairs"], data["rows"]
    _integer(pairs)
    _check(type(rows) is list and len(rows) == pairs * len(PANELS), "missing or duplicate panel")
    groups = {panel: [] for panel in PANELS}
    for index, row in enumerate(rows):
        pair, slot = divmod(index, len(PANELS))
        panel = tuple(PANELS)[slot]
        _, files, sites = PANELS[panel]
        anchors, *answers = SNAPSHOTS[panel]
        _integer(row["locateNs"])
        arms = row["arms"]
        _check(type(arms) is list and len(arms) == 2, "expected two arms")
        expected = dict(pair=pair, panel=panel, locateNs=row["locateNs"], anchorsSha256=anchors,
                        files=files, sites=sites, arms=arms)
        _check(_json(row) == _json(expected), "unexpected panel, order or anchors")
        by_fact = {}
        for fact, arm in zip(_order(pair), arms, strict=True):
            _integer(arm["coldNs"])
            _integer(arm["repeatNs"])
            digest = answers[FACTS.index(fact)]
            expected = dict(fact=fact, coldNs=arm["coldNs"], repeatNs=arm["repeatNs"],
                            reasons=_reasons(panel, fact), coldSha256=digest, repeatSha256=digest)
            _check(_json(arm) == _json(expected), "unexpected arm, order or answers")
            by_fact[fact] = arm
        groups[panel].append((row["locateNs"], by_fact))
    return {panel: _summary(panel, group) for panel, group in groups.items()}


def _summary(panel, group):
    before, after = FACTS
    reasons = {fact: _reasons(panel, fact) for fact in FACTS}
    comparable = all(counts == {"solved": PANELS[panel][2]} for counts in reasons.values())
    result = dict(pairs=len(group), locateMedianNs=median(t for t, _ in group),
                  reasons=reasons, comparable=comparable)
    for phase in ("coldNs", "repeatNs"):
        result[phase] = dict(median={f: median(a[f][phase] for _, a in group) for f in FACTS},
                             medianPairedAfterOverBefore=median(
                                 a[after][phase] / a[before][phase] for _, a in group) if comparable else None)
    return result


def summarize(file: Path):
    """Verify canonical JSON (including duplicate keys), checksum, schedule and pinned identities."""
    raw = file.read_bytes()
    try:
        packet = json.loads(raw)
        _check(raw == _json(packet) and set(packet) == {"data", "sha256"}
               and _hash(packet["data"]) == packet["sha256"], "invalid cost packet")
        return _validate(packet["data"])
    except (KeyError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError("malformed cost packet") from exc
