"""Warm, ordered scalar vs batch decisions for fixed drawing requests."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from evaluation.cwe.replay import engine_digest
from . import observation_batch_cost as bench
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "mask_batch"
MASKS = (1, 2, 4, 3, 6, 5)
CASES = ("shared", "disjoint")
CODE = """def sketch(x,y,z):
    a = [x,y,z]
    b = a
    saved = a[0]
    b[0] = y + z
    display(saved, a[0])
"""
CALL = "display(saved, a[0])"


def inputs(name):
    files, rows = {}, []
    start = CODE.index(CALL)
    for i in range(144):
        file = f"art{i//len(MASKS) if name == 'shared' else i}.py"
        files[file] = CODE
        options = dict(entry="sketch", storage="indexed", inputMask=MASKS[i % len(MASKS)], outputMask=2)
        rows.append((file, start, start+len(CALL), "argument_dependency", options))
    return files, rows


def registration():
    return dict(script=digest(Path(__file__)), timing=digest(Path(bench.__file__)), modes=list(bench._MODES),
                runs=3, inputs={name: bench._digest(inputs(name)) for name in CASES})


def collect(name):
    from jstring import Inspector, Request
    files, rows = inputs(name)
    views = {k: Inspector(files) for k in bench._MODES}
    questions = [Request(*row) for row in rows]
    samples = []
    reference = None
    for r in range(4):
        step = {}
        for mode in (bench._MODES if r%2 else reversed(bench._MODES)):
            ns, replies = bench._measure(views[mode], questions, mode)
            if reference is None:
                reference = replies
            _check(replies == reference and len(replies) == len(rows), "different answers")
            for q, a in zip(questions, replies, strict=True):
                expected = "present" if q.contract["inputMask"] & 6 else "absent"
                fact = a["answer"]["facts"][q.fact]
                _check(a["reason"] == "solved" and fact["comparison"] == expected
                       and fact["dependencies"] == [6], "unexpected drawing answer")
            step[mode] = ns
        if r:
            samples.append(step)
    return dict(samples=samples, responses=sha256(_json(reference)).hexdigest())


def verify(folder):
    data = read(folder / "checks.json")
    _check(data["registration"] == registration() and set(data["cases"]) == set(CASES), "changed batch")
    medians = {}
    for name, group in data["cases"].items():
        pairs = group["samples"]
        _check(len(pairs) == 3 and all(set(p) == set(bench._MODES)
               and all(type(t) is int and t > 0 for t in p.values()) for p in pairs), "changed samples")
        medians[name] = {mode: sorted(p[mode] for p in pairs)[1] for mode in bench._MODES}
    return medians


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    args = parser.parse_args()
    if args.capture:
        args.capture.mkdir(parents=True, exist_ok=False)
        data = dict(engine=engine_digest(), registration=registration(), cases={k: collect(k) for k in CASES})
        (args.capture / "checks.json").write_bytes(_json(data))
        print(verify(args.capture))
    else:
        for system in ("linux", "windows"):
            print(system, verify(ROOT / system))
