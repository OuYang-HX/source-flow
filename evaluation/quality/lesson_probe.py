"""Fixed assertion-statement experiment on inert, pinned classroom inputs only."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
from time import perf_counter_ns
from zipfile import ZipFile

from jstring import Inspector, Request
from evaluation.cwe import scoring
from . import lesson_groups
from .replay import _check
from .scaling import digest, read

HERE = Path(__file__).resolve().parent
REGISTER = HERE / "results/lesson_groups/registration.json"
REGISTERED = "856a71ddb1aceb4519197d2ba8bede616306376237f16f935c03759b1f019d00"
BEFORE, AFTER = "assertion_paths", "local_assertions"


def labels():
    _check(digest(REGISTER) == REGISTERED, "changed method registration")
    return read(REGISTER)["cases"]


def sources(archive):
    _check(digest(archive) == lesson_groups.SHA256, "expected SARD 111 Java archive")
    with ZipFile(archive) as data:
        return {str(c["number"]): data.read(c["path"]) for c in labels()}


def locate(binary, lang, texts):
    """One fixed batch per language. Rule labels do not decide weakness or role."""
    extension = {"java": "java", "python": "py"}[lang]
    product = {}
    with TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        (root / "sgconfig.yml").write_bytes(b"ruleDirs: []\n")
        names = {}
        for index, (label, source) in enumerate(texts.items()):
            name = "Unit" + str(index) + "." + extension
            names[name] = label
            (root / name).write_bytes(source)
            product[label] = dict(sha256=sha256(source).hexdigest(), file=name, declarations=[], assertions=[])
        rule = HERE / "assertions" / (lang + ".yml")
        cmd = [str(binary), "scan", "--config", "sgconfig.yml", "--rule", str(rule), "--json=compact", *names]
        matches = json.loads(subprocess.run(cmd, cwd=root, capture_output=True, check=True, timeout=45).stdout)
        for hit in matches:
            key = "classroom-" + lang + "-"
            kind = {key + "assertion": "assertions", key + "declaration": "declarations"}[hit["ruleId"]]
            tag = names[Path(hit["file"]).name]
            text, scope = texts[tag], hit["range"]["byteOffset"]
            start, end = scope["start"], scope["end"]
            _check(type(start) is int and type(end) is int and 0 <= start < end <= len(text)
                   and text[start:end] == hit["text"].encode("utf8"), "location disagreement")
            product[tag][kind].append([start, end])
    for row in product.values():
        for field in ("assertions", "declarations"):
            points = row[field]
            points.sort()
            _check(len(points) == len(set(map(tuple, points))), "duplicate anchor")
    return product


def decide(texts, locations, name):
    _check(texts.keys() == locations.keys(), "incomplete locator batch")
    answer = {}
    for key, source in texts.items():
        points = locations[key]
        _check(sha256(source).hexdigest() == points["sha256"], "changed source")
        file = points["file"]
        view = Inspector({file: source})
        requests = [Request(file, *span, fact=name) for span in points["assertions"]]
        result = view.decide_many(requests)
        _check(len(result) == len(requests), "incomplete batch")
        answer[key] = [r.to_dict() for r in result]
    return answer


def capture(binary, archive):
    texts = sources(archive)
    t = perf_counter_ns()
    anchors = locate(binary, "java", texts)
    mark = perf_counter_ns()
    before = decide(texts, anchors, BEFORE)
    mid = perf_counter_ns()
    after = decide(texts, anchors, AFTER)
    end = perf_counter_ns()
    for name, original in ((AFTER, after), (BEFORE, before)):
        reordered = dict(reversed(list(texts.items())))
        _check(decide(reordered, anchors, name) == original, "different reversed result")
    return dict(anchors=anchors, **{BEFORE: before, AFTER: after}), dict(
        scanNs=mark - t, beforeNs=mid - mark, afterNs=end - mid)


def classify(reply, name, point):
    """A negative needs the entire enabled Boolean domain, including earlier failures."""
    if reply["reason"] != "solved":
        _check(reply["diagnostics"], "missing abstention reason")
        return "unknown"
    answer = reply["answer"]
    fact = answer["facts"][name]
    span = dict(zip(("start", "end"), point, strict=True))
    _check(fact["complete"] is True and not fact["reasons"]
           and answer["byteOffset"] == fact["byteOffset"] == span
           and fact["domain"] == "all-boolean-inputs" and fact["inputs"] == fact["universe"]
           and 0 < fact["inputs"] <= 256, "invalid domain")
    for mode in ("enabled", "disabled"):
        report = fact[mode]
        groups = report["rows"]
        _check(set(groups) == {"passed", "stopped", "returned", "earlierStop", "bypassed", "skipped"}
               and report["counts"] == {k: len(r) for k, r in groups.items()}
               and sorted(v for r in groups.values() for v in r) == list(range(fact["inputs"])),
               "incomplete outcome partition")
        _check(not groups["skipped"] if mode == "enabled" else
               not (groups["passed"] or groups["stopped"] or groups["earlierStop"]), "mode mismatch")
    return "retain" if fact["enabled"]["counts"]["stopped"] else "exclude"


def _report(rows):
    grade = scoring.score(rows)
    grade["unmatched"] = sum(s.raw == 0 for s in rows)
    return grade


def score(packet, name):
    anchors, replies = packet["anchors"], packet[name]
    cases = labels()
    _check(anchors.keys() == replies.keys() == {str(c["number"]) for c in cases}, "missing file")
    direct, guarded, outcomes, unused, decisions = [], [], [], Counter(), Counter()
    for c in cases:
        number, variant = str(c["number"]), c["variant"]
        locations = anchors[number]
        _check(locations["declarations"] == [[m["start_byte"], m["end_byte"]] for m in c["methods"]],
               "method boundaries differ from registration")
        sites = [[] for _ in c["methods"]]
        for p, reply in zip(locations["assertions"], replies[number], strict=True):
            i, = (i for i, m in enumerate(c["methods"]) if m["start_byte"] <= p[0] < p[1] <= m["end_byte"])
            if reply.get("answer") is not None:
                _check(reply["answer"]["file"] == locations["file"], "different source file")
            sites[i].append(classify(reply, name, p))
        for m, group in zip(c["methods"], sites, strict=True):
            label = m["label"]
            if label is None:
                unused.update(methods=1, sites=len(group))
                continue
            key = number + "/" + m["name"]
            selected = len(group)
            retained = sum(item != "exclude" for item in group)
            decisions.update(group)
            record = (key, 617, c["family"], variant, label)
            direct.append(scoring.Sample(*record, selected, retained))
            fallback = int(not selected)
            guarded.append(scoring.Sample(*record, selected + fallback, retained + fallback))
            part = "calibration" if int(variant) % 3 == 0 else "held"
            outcomes.append(dict(id=key, label=label, group=part, selected=selected, retained=retained,
                                 unknown=group.count("unknown"), excluded=group.count("exclude")))
    _check(len(direct) == 94 and sum(s.label for s in direct) == 34 and unused["methods"] == 72,
           "method denominator")
    split = {part: _report([s for s, r in zip(direct, outcomes, strict=True) if r["group"] == part])
             for part in ("calibration", "held")}
    return dict(direct=_report(direct), fallback=_report(guarded), split=split, records=outcomes,
                sites=decisions, unused=unused, methodsWithUnknown=sum(bool(r["unknown"]) for r in outcomes))
