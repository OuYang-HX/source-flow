"""Integrity-pinned, source-only IFSpec classroom comparison. No Java execution."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from time import perf_counter_ns
from xml.etree import ElementTree

from evaluation.cwe.replay import engine_digest
from jstring import Inspector, Request
from . import finite_positions
from .replay import _check, _json
from .scaling import HERE, digest, read

UPSTREAM = "916bdac9f17b25f4edf6c53151589d7ab560f9fb"
FILES = "5d971d42e855b82eae154209ab7885a67f280653e8f860d2af3e952e49489677"
ROOT = HERE / "results" / "if_classroom"
SELECTOR = {"outputs-java": "return_statement"}
NAMES = (
    "Aliasing-ControlFlow-Insecure", "Aliasing-ControlFlow-secure", "Aliasing-InterProcedural-Insecure",
    "Aliasing-InterProcedural-secure", "Aliasing-Nested-Insecure", "Aliasing-Nested-secure",
    "Aliasing-Simple-Insecure", "Aliasing-Simple-secure", "Aliasing-StrongUpdate-secure",
    "ArrayCopyDirectLeak", "ArrayIndexSensitivity-secure", "ArraySizeStrongUpdate",
    "Arrays-ImplicitLeak-Insecure", "Arrays-ImplicitLeak-secure", "BooleanOperations-Insecure",
    "BooleanOperations-secure", "CallContext", "ConditionalLekage",
    "Deepalias1", "Deepalias2", "Deepcall1",
    "Deepcall2", "DirectAssignment-secure", "DirectAssignment",
    "DirectAssignmentLeak", "HighConditionalIncrementalLeak-Insecure", "HighConditionalIncrementalLeak-secure",
    "IFLoop", "IFLoop2", "IFMethodContract",
    "IFMethodContract2", "ObjectSensLeak", "Polynomial",
    "StaticDispatching", "simpleArraySize", "simpleConditionalAssignmentEqual",
    "simpleErasureByConditionalChecks", "simpleTypes", "simpleTypesCastingError",
)
MODES = ("operands", "conditions")


def _sha(value):
    return sha256(json.dumps(value, separators=(",", ":"), sort_keys=True).encode()).hexdigest()


def spec(raw):
    """Use only input domains without an allowed flow to the single output."""
    xml = ElementTree.fromstring(raw)
    sources, sinks = xml.findall(".//source/*"), xml.findall(".//sink/*")
    if not (sources and all(x.tag == "parameter" for x in sources)
            and len(sinks) == 1 and sinks[0].tag == "returnvalue"):
        return None
    target = sinks[0]
    cls, signature = target.attrib["class"], target.attrib["method"]
    assignment = {a.attrib["handle"]: a.attrib["domain"] for a in xml.findall(".//assign")}
    roles = {x: assignment[item.attrib["handle"]] for item in xml.findall(".//assignable")
             for tag in ("source", "sink") for x in item.findall(".//" + tag + "/*")}
    allowed = {(f.attrib["from"], f.attrib["to"]) for f in xml.findall(".//flow")}
    _check(len(set(assignment.values())) == 2 and len(allowed) == 1, "unexpected policy domains")
    mask = 0
    for source in sources:
        _check(source.get("class") == cls and source.get("method") == signature,
               "expected sources of the same declared result")
        a, b = roles[source], roles[target]
        if a != b and (a, b) not in allowed:
            slot = int(source.attrib["parameter"])
            _check(1 <= slot <= 8, "unsupported RIFL position")
            mask |= 1 << (slot - 1)
    _check(mask, "no restricted formal")
    name, params = signature[:-1].split("(")
    return dict(owner=cls, name=name, types=params.split(","), inputMask=mask)


def split(name):
    # Keep paired names together and split before observing the analyzer.
    key = re.sub(r"-(?:insecure|secure)$", "", name, flags=re.I)
    key = re.sub(r"\d+$", "", key)
    return "calibration" if int(_sha(key)[:2], 16) % 2 else "heldout"


def verified(parent):
    files = {}
    for name in NAMES:
        for path in (parent / name).rglob("*"):
            if path.is_file() and path.suffix in {".txt", ".java", ".xml"}:
                _check(not path.is_symlink() and path.stat().st_size <= 1048576, "invalid input")
                files[path.relative_to(parent).as_posix()] = sha256(path.read_bytes()).hexdigest()
    _check(len(files) == 313 and _sha(files) == FILES, "changed classroom archive")
    plans, labels, skipped = {}, {}, []
    for i, name in enumerate(NAMES):
        folder = parent / name
        policy = spec((folder / "rifl.xml").read_bytes())
        if policy is None:
            skipped.append(name)
            continue
        key = f"item{i:02}"
        sources = {f"Sheet{j}.java": p.read_bytes() for j, p in enumerate(sorted(folder.rglob("*.java")))}
        plans[key] = sources, policy
        truth = (folder / "ground-truth.txt").read_bytes().split()[0].decode("ascii")
        _check(truth in ("SECURE", "INSECURE"), "unknown label")
        labels[key] = dict(name=name, split=split(name), positive=truth == "INSECURE")
    _check(len(plans) == 22 and len(skipped) == 17, "changed policy denominator")
    return plans, labels, skipped


def _entry(view, sources, policy):
    methods = []
    for filename in sources:
        root = view.evaluator.root_of(filename)
        if not root or root.has_error:
            return None
        for cls in root.named_children:
            if (cls.type != "class_declaration"
                    or cls.child_by_field_name("name").text.decode() != policy["owner"].split(".")[-1]):
                continue
            for fn in cls.child_by_field_name("body").named_children:
                if fn.type != "method_declaration" or fn.child_by_field_name("name").text.decode() != policy["name"]:
                    continue
                slots = [p for p in fn.child_by_field_name("parameters").named_children if not p.is_extra]
                if len(slots) == len(policy["types"]) and fn.child_by_field_name("body"):
                    methods.append((filename, fn, slots))
    if len(methods) != 1:
        return None
    filename, fn, slots = methods[0]
    if any(p.type != "formal_parameter" or p.child_by_field_name("dimensions")
           or p.child_by_field_name("type").text.decode().replace(" ", "").split(".")[-1] != t.strip().split(".")[-1]
           for p, t in zip(slots, policy["types"], strict=True)):
        return None
    todo = [fn.child_by_field_name("body")]
    returns = []
    while todo:
        node = todo.pop()
        if node.type in {"lambda_expression", "class_body", "method_declaration", "constructor_declaration"}:
            continue
        if node.type == "return_statement":
            returns.append(node.byte_range)
        todo.extend(node.named_children)
    return filename, sorted(returns)


def observe(plans, modes=MODES):
    start = perf_counter_ns()
    population = {}
    answers = {}
    for key, (sources, policy) in plans.items():
        # Fixed adapter budget before dispatch. Keep these in the denominator.
        if sum(map(len, sources.values())) > 262144:
            answers[key] = dict(status="size-limit", hits=0, decisions={})
            continue
        for file, data in sources.items():
            population[key + file] = (key, data.decode("utf-8"), [])
    hits = finite_positions.collect(population, SELECTOR)
    after_scan = perf_counter_ns()
    times = Counter(locate=after_scan-start)
    for key, (sources, policy) in plans.items():
        if key in answers:
            continue
        start = perf_counter_ns()
        view = Inspector(sources)
        method = _entry(view, sources, policy)
        row = dict(status="declaration", hits=sum(len(hits[key + name]) for name in sources), decisions={})
        answers[key] = row
        if method is not None:
            filename, returns = method
            row["returns"] = [list(r) for r in returns]
            matches = hits[key + filename]
            row["matched"] = sum(["outputs-java", a, b] in matches for a, b in returns)
            if len(returns) != 1:
                row.update(status="return-count")
            elif row["matched"] != 1:
                row.update(status="unlocated")
            else:
                row.update(status="located")
        times["bind"] += perf_counter_ns()-start
        if row["status"] != "located":
            continue
        for mode in modes:
            contract = dict(selection="return", entry=policy["name"], inputMask=policy["inputMask"], outputMask=1)
            if mode == "conditions":
                contract.update(conditions="definitions")
            q = Request(filename, *returns[0], "argument_dependency", contract)
            start = perf_counter_ns()
            decision = view.decide(q).to_dict()
            times[mode] += perf_counter_ns()-start
            fact = decision["answer"]["facts"]["argument_dependency"]
            _check(decision["reason"] in ("solved", "unsupported", "exhausted")
                   and fact["status"] == decision["reason"], "unexpected analyzer failure")
            row["decisions"][mode] = {k: fact[k] for k in (
                "comparison", "status", "reasons", "dependencies", "conditionDependencies", "valueDependencies")
                if k in fact}
    return answers, dict(times)


def score(labels, answers, modes=MODES):
    _check(labels.keys() == answers.keys(), "missing data")
    result = {}
    for mode in modes:
        groups = {k: Counter() for k in ("calibration", "heldout", "total")}
        for key, label in labels.items():
            row = answers[key]
            found = row["status"] == "located"
            _check((mode in row["decisions"]) == found, "missing or extra measurement")
            ans = row["decisions"].get(mode, {}).get("comparison", "unknown")
            _check(ans in ("absent", "present", "unknown"), "unknown comparison")
            positive = label["positive"]
            sent = ans != "absent"
            # Every unknown stays in the simulated queue, including missing
            # locations. Report false positives on determinate answers too.
            for name in (label["split"], "total"):
                c = groups[name]
                c.update(dict(inputs=1, eligiblePositive=int(positive), located=int(found), selected=int(sent)))
                c[ans] += 1
                c[("tp" if positive else "fp") if sent else ("fn" if positive else "tn")] += 1
                if ans == "unknown":
                    c["unknownPositive" if positive else "unknownNegative"] += 1
                elif sent and not positive:
                    c["positiveOnNegative"] += 1
        result[mode] = groups
    return result


def registration():
    return dict(upstream=UPSTREAM, inputs=FILES, harness=digest(Path(__file__)),
                locator=digest(Path(finite_positions.__file__)),
                selector=sha256(finite_positions.render(SELECTOR)).hexdigest())


def observations(folder=ROOT):
    raw = read(folder / "observations.json")
    checks = read(folder / "checks.json")
    _check(checks["registration"] == registration() and checks["receipt"] == _sha(raw), "changed evidence")
    _check((folder / "returns.yml").read_bytes() == finite_positions.render(SELECTOR), "changed rule")
    counts = score(raw["labels"], raw["answers"])
    _check(counts == checks["scores"], "changed scoring")
    return counts


def capture(directory, folder):
    plans, labels, excluded = verified(directory)
    answers, times = observe(plans)
    raw = dict(labels=labels, excluded=excluded, answers=answers)
    checks = dict(engine=engine_digest(), registration=registration(), receipt=_sha(raw), timesNs=times,
                  scores=score(labels, answers))
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "returns.yml").write_bytes(finite_positions.render(SELECTOR))
    (folder / "observations.json").write_bytes(_json(raw))
    (folder / "checks.json").write_bytes(_json(checks))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--java-source", type=Path)
    parser.add_argument("--verify", type=Path, default=ROOT)
    args = parser.parse_args()
    if args.capture:
        if not args.java_source:
            parser.error("--capture requires --java-source")
        capture(args.java_source, args.capture)
    else:
        print(json.dumps(observations(args.verify), sort_keys=True))
