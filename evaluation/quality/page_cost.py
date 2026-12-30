"""Measure only the review CLI's synthetic context-pages output boundary."""
import argparse
import gc
import hashlib
import importlib.util
import json
import platform
import statistics
import sys
import time
import tracemalloc
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

SIZES = (32, 512, 2048, 8192)
BUDGET = 65536
ARMS = ("join", "spool")
ORDERS = (ARMS, ARMS[::-1]) * 4


def fixture(size):
    return dict(base=None, head="canvas", summary={"needsReview": size},
                sourceErrors=[], mappingLimited=[], items=[
                    dict(file=f"画布/色板-{i:05}.py", ruleId="palette", capture="COLOR",
                         status="added", reasons=["new swatch"], needsReview=True)
                    for i in range(size)])


class Sink:
    def __init__(self):
        self.digest = hashlib.sha256()
        self.pages = self.size = 0

    def write(self, block):
        self.digest.update(block)
        self.pages += block.count(b"\n")
        self.size += len(block)
        return len(block)

    def result(self):
        return dict(sha256=self.digest.hexdigest(), pages=self.pages, bytes=self.size)


def fingerprint(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def load(baseline, candidate):
    roots = [root.resolve() / "jstring" for root in (baseline, candidate)]
    snapshots = [root / "review_cli.py" for root in roots]
    if fingerprint(snapshots[0]) == fingerprint(snapshots[1]):
        raise ValueError("expected distinct CLI snapshots")
    if (b'b"".join(context_pages(' not in snapshots[0].read_bytes()
            or b"SpooledTemporaryFile(max_size=256 * 1024)" not in snapshots[1].read_bytes()):
        raise ValueError("unexpected join or spool snapshot")
    sys.path.insert(0, str(roots[1].parent))
    from jstring import review_cli, review_context
    import jstring.git_snapshot
    import jstring.review

    if any(Path(module.__file__).resolve().parent != roots[1]
           for module in (review_cli, review_context, jstring.git_snapshot,
                          sys.modules["jstring.review"])):
        raise ValueError("unexpected candidate import")
    spec = importlib.util.spec_from_file_location("jstring._join_cli", snapshots[0])
    old = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(old)
    hashes = dict(join=fingerprint(snapshots[0]), spool=fingerprint(snapshots[1]),
                  context=fingerprint(roots[1] / "review_context.py"), driver=fingerprint(Path(__file__)))
    return {"join": old, "spool": review_cli}, review_context.context_pages, hashes


def expected(report, pages):
    sink = Sink()
    offset = 0
    for data in pages(report, max_bytes=BUDGET):
        page = json.loads(data)
        if len(data) > BUDGET or not data.endswith(b"\n") or page["offset"] != offset:
            raise ValueError("invalid page boundary")
        for item in page["items"]:
            if item["file"] != report["items"][offset]["file"]:
                raise ValueError("item order")
            offset += 1
        if page["omitted"] != len(report["items"]) - offset:
            raise ValueError("omitted count")
        sink.write(data)
    if offset != len(report["items"]):
        raise ValueError("missing items")
    return sink.result()


def measure(cli, report, peak):
    parser = argparse.ArgumentParser()
    cli.add_review(parser.add_subparsers())
    args = parser.parse_args(["review", "--units", "--format", "context-pages",
                              "--context-bytes", str(BUDGET), "canvas.py"])
    if hasattr(args, "spool_pages"):
        args.spool_pages = True  # Preserve the two-arm protocol on opt-in versions.
    pair = SimpleNamespace(after={}, base_id=None, head_id="canvas")
    sink = Sink()
    with patch("jstring.git_snapshot.read_pair", lambda *a, **kw: pair), \
            patch("jstring.review.review", lambda *a, **kw: report), \
            patch("sys.stdout", SimpleNamespace(buffer=sink)):
        gc.collect()
        if tracemalloc.is_tracing():
            raise RuntimeError("disable external allocation tracing")
        if peak:
            tracemalloc.start()
            try:
                status = cli._run(args)
                metrics = dict(peak_bytes=tracemalloc.get_traced_memory()[1])
            finally:
                tracemalloc.stop()
        else:
            cpu = time.process_time_ns()
            start = time.perf_counter_ns()
            status = cli._run(args)
            elapsed = time.perf_counter_ns() - start
            metrics = dict(wall_ns=elapsed, cpu_ns=time.process_time_ns() - cpu)
    if status != 0:
        raise ValueError("CLI failed")
    return dict(output=sink.result(), **metrics)


def collect(clis, pages, hashes):
    cases = []
    for size in SIZES:
        report = fixture(size)
        target = expected(report, pages)

        def sample(arm, peak=False):
            result = measure(clis[arm], report, peak)
            if result["output"] != target:
                raise ValueError(f"output mismatch: {size} {arm}")
            return dict(arm=arm, **result)

        for arm in ARMS:
            sample(arm)
        pairs = [[sample(arm) for arm in order] for order in ORDERS]
        peaks = [sample(arm, True) for arm in ARMS]
        cases.append(dict(items=size, pairs=pairs, peaks=peaks))
    return dict(version=1, hashes=hashes, budget=BUDGET, system=sys.platform,
                python=platform.python_version(), cases=cases)


def audit(data, pages, hashes):
    if (data["version"] != 1 or data["budget"] != BUDGET or data["hashes"] != hashes
            or [case["items"] for case in data["cases"]] != list(SIZES)):
        raise ValueError("unexpected protocol, sources or sizes")
    summaries = []
    for case in data["cases"]:
        target = expected(fixture(case["items"]), pages)
        pairs = case["pairs"]
        peaks = case["peaks"]
        if len(pairs) != len(ORDERS):
            raise ValueError("pair count")
        for group, order in zip(pairs + [peaks], ORDERS + (ARMS,)):
            if tuple(row["arm"] for row in group) != order:
                raise ValueError("arm order")
            fields = ("peak_bytes",) if group is peaks else ("wall_ns", "cpu_ns")
            for row in group:
                if row["output"] != target or set(row) != {"arm", "output", *fields}:
                    raise ValueError("output or metric mismatch")
                for key in fields:
                    if type(row[key]) is not int or row[key] < int(key != "cpu_ns"):
                        raise ValueError("invalid measurement")
        summary = dict(items=case["items"], output=target, consistent=True)
        for peak in peaks:
            arm = peak["arm"]
            samples = [r for pair in pairs for r in pair if r["arm"] == arm]
            summary[arm] = dict(peak_bytes=peak["peak_bytes"],
                                median_wall_ns=statistics.median(r["wall_ns"] for r in samples),
                                median_cpu_ns=statistics.median(r["cpu_ns"] for r in samples))
        summaries.append(summary)
    return dict(system=data["system"], python=data["python"], cases=summaries)


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("run", "audit"):
        sub = commands.add_parser(command)
        sub.add_argument("--baseline", type=Path, required=True)
        sub.add_argument("--candidate", type=Path, required=True)
        if command == "run":
            sub.add_argument("--output", type=Path, required=True)
        else:
            sub.add_argument("inputs", nargs="+", type=Path)
    args = parser.parse_args()
    clis, pages, hashes = load(args.baseline, args.candidate)
    if args.command == "run":
        if args.output.exists():
            parser.error("output exists")
        data = collect(clis, pages, hashes)
        result = audit(data, pages, hashes)
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(data, stream, indent=2)
        print(json.dumps(result))
    else:
        for path in args.inputs:
            print(json.dumps(audit(json.loads(path.read_text(encoding="utf-8")), pages, hashes)))


if __name__ == "__main__":
    main()
