"""Freeze, measure and replay two Java drawing workloads. Verification uses only stdlib."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import importlib.metadata
import io
import json
import math
from pathlib import Path
import platform
import shutil
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

HERE = Path(__file__).resolve()
EXAMPLE = HERE.parents[2] / "examples" / "dataflow"
RULE = EXAMPLE / "width.yml"
BASE = "50f69f18cfe3e2824eaeaf7acba64dadad02a481bd8805e2987661ccd8a661a8"
SCANNER = "ast-grep 0.51.4"
SIZES = (100, 800, 1200, 3000, 5000)
SPARSE = tuple(f"sparse{n}" for n in SIZES) + ("unicode",)
DENSE = tuple(f"dense{n}" for n in SIZES)
CASES = SPARSE + DENSE
POLICY = {
    "base": {"inspector": {}, "annotate": {}},
    "candidate": {"inspector": {"java_index": "declarations"}, "annotate": {"window": 256}},
}
FACTS = "state,constraints"
# Independently derived from the two drawings. The guarded argument has no single value.
EXPECTED = {
    "fixed": ["Layout.pad(columns)", 4, 4, 4, "cross", "callee"],
    "mirrored": ["row.width", 7, 7, 7, "cross", "field-write"],
    "saved": ["saved", 3, 3, 3, "local", "definition"],
    "bounded": ["size + 2", None, 3, 10, "local", "guard"],
}
PHASES = ("scan", "read", "snapshot", "solve", "emit", "live", "total")
MARK = b"src/ui####/"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return sha256(data).hexdigest()


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def save(path, value):
    with path.open("xb") as stream:
        stream.write(encode(value))


def load(path):
    return json.loads(path.read_bytes())


def engine_digest(tree):
    root = tree / "jstring"
    require((root / "__init__.py").is_file(), "expected trusted source-flow source tree")
    result = sha256()
    for path in sorted(root.rglob("*.py"), key=lambda p: p.relative_to(root).as_posix()):
        result.update(encode([path.relative_to(root).as_posix(), digest(path.read_text("utf8").encode())]))
    return result.hexdigest()


def fixture(case):
    """Same package substitution as pipeline_cost.fixture, independent of jstring."""
    require(case in CASES, "unregistered workload")
    count = 1 if case == "unicode" else int(case.removeprefix("sparse").removeprefix("dense")) // 2
    templates = {k: (EXAMPLE / (k + ".java")).read_bytes() for k in ("Panel", "Layout")}
    files = {}
    for i in range(count):
        package = f"ui{i:04}"
        for name, source in templates.items():
            require(source.count(b"package ui;") == 1, "unexpected drawing package")
            code = source.replace(b"package ui;", f"package {package};".encode())
            if case == "unicode":
                code = "// 画布的宽度 🎨\n".encode() + code
            files[f"src/{package}/{name}.java"] = code
    if case == "unicode":
        # Different slopes, offsets, widths, package names and numbers of segments.
        for i in range(300):
            lines = [f"package art{i};", f"final class Stroke{i} {{",
                     f"  static int project{i}(int 起点) {{", f"    int 位置 = 起点 + {i};"]
            for j in range(136 + i % 23):
                lines.append(f"    位置 = (位置 * {1 + (17*i + j) % 11} + {i*151 + j}) % {512 + i + j};"
                             f" // 线段 {i}.{j}")
            lines.extend(["    return 位置;", "  }", "}", ""])
            files[f"src/art{i}/Stroke{i}.java"] = "\n".join(lines).encode()
    return files


def specification(files):
    return dict(files=len(files), bytes=sum(map(len, files.values())),
                lines=sum(len(b.splitlines()) for b in files.values()),
                sha256=digest(encode([[name, digest(b)] for name, b in files.items()])))


def targets(case, files):
    return list(files) if case in DENSE else ["src/ui0000/Panel.java"]


def protocol():
    work = {}
    for case in CASES:
        files = fixture(case)
        selected = targets(case, files)
        work[case] = dict(**specification(files), scanFiles=len(selected),
                          captures=4 * sum(f.endswith("/Panel.java") for f in selected),
                          rounds=6 if case in DENSE else 24)
    return dict(schema=1, baseline=BASE, script=digest(HERE.read_text("utf8").encode()), workloads=work,
                policy=POLICY, scanner=SCANNER, rule=digest(RULE.read_bytes()), threads=1,
                capture="WIDTH", facts=FACTS, expectations=EXPECTED, phases=list(PHASES),
                duration="ns", rss="one separate fresh process, VmHWM KiB before verification",
                order="RSS then rotate sparse and dense separately; reverse pair on alternating rounds",
                statistics="median, nearest-rank P95 only for sparse; all dense samples")


def plan(paired):
    for case in CASES:
        for arm in (POLICY if paired else ("base",)):
            yield case, arm, -1
    for cases, rounds in ((SPARSE, 24), (DENSE, 6)):
        for i in range(rounds):
            offset = i % len(cases)
            for case in cases[offset:] + cases[:offset]:
                arms = ["base", "candidate"] if paired else ["base"]
                if (i + cases.index(case)) % 2:
                    arms.reverse()
                for arm in arms:
                    yield case, arm, i


def pack(data):
    """Run-length encode adjacent identical four-record groups after replacing package prefixes."""
    lines = data.splitlines(keepends=True)
    require(lines and len(lines) % 4 == 0, "missing record")
    blocks = {}
    runs = []
    for i in range(len(lines) // 4):
        original = b"".join(lines[4*i:4*i+4])
        prefix = f"src/ui{i:04}/".encode()
        require(prefix in original and MARK not in original, "unexpected package order")
        block = original.replace(prefix, MARK).decode()
        index = blocks.setdefault(block, len(blocks))
        if runs and runs[-1][0] == index:
            runs[-1][1] += 1
        else:
            runs.append([index, 1])
    return dict(blocks=list(blocks), runs=runs)


def worker(tree, scanner, case, arm, memory):
    """Each invocation owns one Inspector. Only import trusted tooling, never the drawing data."""
    sys.path.insert(0, str(tree))
    import jstring
    from jstring import Inspector
    require(Path(jstring.__file__).resolve().parent == tree / "jstring", "wrong package")
    names = sys.stdin.read().splitlines()
    command = [scanner, "scan", "--rule", str(RULE), "--json=stream", "--threads", "1",
               "--no-ignore", "global", "--no-ignore", "parent", *targets(case, names)]
    options = POLICY[arm]
    start = perf_counter_ns()
    raw = subprocess.check_output(command, timeout=120)
    scanned = perf_counter_ns()
    files = {name: Path(name).read_bytes() for name in names}
    read = perf_counter_ns()
    view = Inspector(files, **options["inspector"])
    built = perf_counter_ns()
    rows = list(view.annotate(io.StringIO(raw.decode()), captures="WIDTH", facts=FACTS,
                              **options["annotate"]))
    solved = perf_counter_ns()
    data = b"".join((json.dumps(r, ensure_ascii=False, allow_nan=False) + "\n").encode() for r in rows)
    end = perf_counter_ns()
    if memory:
        high = next(s for s in Path("/proc/self/status").read_text().splitlines() if s.startswith("VmHWM:"))
        times = dict(peakKiB=int(high.split()[1]))
    else:
        times = dict(scan=scanned-start, read=read-scanned, snapshot=built-read, solve=solved-built,
                     emit=end-solved, live=end-scanned, total=end-start)
    return dict(times=times, source=specification(files)["sha256"], input=digest(raw), output=digest(data),
                inputBytes=len(raw), outputBytes=len(data), records=pack(data))


def run(folder, base, candidate, scanner):
    spec = protocol()
    require(spec == load(folder / "protocol.json"), "changed preregistration")
    exe = str(Path(shutil.which(scanner) or scanner).resolve())
    require(subprocess.check_output([exe, "--version"], text=True).strip() == SCANNER, "wrong scanner")
    trees = {"base": base.resolve()}
    if candidate:
        trees["candidate"] = candidate.resolve()
    engines = {k: engine_digest(v) for k, v in trees.items()}
    require(engines["base"] == BASE, "expected frozen release")
    if candidate:
        prior = load(folder / "baseline.json")
        require(prior["engines"]["base"] == engines["base"] and prior["protocol"] == digest(encode(spec)),
                "different baseline")
    packet = dict(protocol=digest(encode(spec)), engines=engines, observations={}, trials=[],
                  python=platform.python_version(), system=platform.system(),
                  dependencies={p: importlib.metadata.version(p) for p in ("tree-sitter", "tree-sitter-java")})
    stem = "paired" if candidate else "baseline"
    archive = folder / (stem + ".json")
    require(not archive.exists(), "use fresh destination")
    with TemporaryDirectory(dir=folder) as tmp:
        names = {}
        for case in CASES:
            files = fixture(case)
            names[case] = "\n".join(files)
            for name, source in files.items():
                path = Path(tmp) / case / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(source)
        for case, arm, i in plan(bool(candidate)):
            command = [sys.executable, "-I", "-B", str(HERE), "_one", str(trees[arm]),
                       exe, case, arm, str(i)]
            raw = subprocess.check_output(command, cwd=Path(tmp) / case, input=names[case].encode(), timeout=300)
            row = json.loads(raw)
            trial = [case, arm, i, row.pop("times"), digest(encode(row))]
            prior = packet["observations"].setdefault(case, {}).setdefault(arm, row)
            require(row == prior, f"unstable output {case}/{arm}/{i}")
            packet["trials"].append(trial)
            print(case, arm, i, trial[3].get("total", trial[3].get("peakKiB")), flush=True)
    require(protocol() == spec and engines == {k: engine_digest(v) for k, v in trees.items()},
            "changed fixture, driver or engine")
    save(archive, packet)
    save(folder / (stem + "-summary.json"), summarize(packet, spec, bool(candidate)))


def evidence_gap(fact, files, panel, role, where):
    wanted = panel.replace("Panel.java", "Layout.java") if where == "cross" else panel
    anchor = {"callee": b"columns + 1", "field-write": b"row.width = width",
              "definition": b"saved = columns", "guard": b"size < 1"}[role]
    found = False
    for item in fact.get("evidence", []):
        path = item["file"]
        if path not in (panel, wanted):
            return True
        src = files[path]
        lo, hi = [item["byteOffset"][k] for k in ("start", "end")]
        if not (0 <= lo < hi <= len(src)) or item["line"] != 1 + src[:lo].count(b"\n"):
            return True
        if path == wanted and item["role"] == role and anchor in src[lo:hi]:
            found = True
    return not found


def classify(analysis, panel, tag, location, files):
    text, value, lo, hi, where, role = EXPECTED[tag]
    if not isinstance(analysis, dict) or "error" in analysis or "facts" not in analysis:
        return ("failure", "none", "none", True, ())
    src = files[panel]
    require(analysis["file"] == panel and analysis["scope"] == ["Panel", tag]
            and analysis["language"] == "java" and analysis["byteOffset"] == location
            and analysis["line"] == 1 + src[:location["start"]].count(b"\n"), "wrong answer location")
    facts = analysis["facts"]
    if any(name not in facts or type(facts[name].get("complete")) is not bool
           for name in ("state", "constraints")):
        return ("failure", "none", "none", True, ())
    state, limits = facts["state"], facts["constraints"]
    reasons = tuple(sorted(set(state["reasons"] + limits["reasons"])))
    if state["complete"] or "value" in state:
        scalar = ("right" if state["complete"] and type(state.get("value")) is int
                  and state["value"] == value else "wrong")
    else:
        scalar = ("open" if value is None and state.get("kind") == "integer"
                  and state["reasons"] and not any("limit exceeded" in r for r in reasons) else "unknown")
    if limits["complete"] or "interval" in limits:
        interval = ("right" if limits["complete"] and
                    encode(limits.get("interval")) == encode(dict(lower=lo, upper=hi)) else "wrong")
    else:
        interval = "unknown"
    gap = any(evidence_gap(f, files, panel, role, where) for f in (state, limits))
    if "wrong" in (scalar, interval):
        status = "wrong"
    elif "unknown" in (scalar, interval):
        status = "unresolved"
    else:
        status = "correct"
    return status, scalar, interval, gap, reasons


def replay(row, case, files, work):
    """Reconstruct both streams byte-for-byte and check every expected drawing position."""
    require(row["source"] == work["sha256"], "source changed")
    blocks, runs = row["records"]["blocks"], row["records"]["runs"]
    require(all(type(j) is int and 0 <= j < len(blocks) and type(n) is int and n > 0
                for j, n in runs) and 4 * sum(n for _, n in runs) == work["captures"], "bad run lengths")
    expanded = (blocks[j] for j, n in runs for _ in range(n))
    incoming, outgoing = sha256(), sha256()
    read_bytes = written = 0
    positions = []
    for i, block in enumerate(expanded):
        prefix = f"src/ui{i:04}/"
        panel = prefix + "Panel.java"
        data = block.encode().replace(MARK, prefix.encode())
        outgoing.update(data)
        written += len(data)
        for tag, line in zip(EXPECTED, data.splitlines(), strict=True):
            entry = json.loads(line)
            analysis = entry.pop("analysis", None)
            raw = (json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
            incoming.update(raw)
            read_bytes += len(raw)
            text = EXPECTED[tag][0]
            call = f"drawWidth({text})".encode()
            source = files[panel]
            start = source.index(call)
            offset = start + len(b"drawWidth(")
            location = dict(start=offset, end=offset + len(text.encode()))
            cap = entry["metaVariables"]["single"]["WIDTH"]
            require(entry["file"] == panel and entry["ruleId"] == "ui-width" and entry["language"] == "Java"
                    and entry["text"].encode() == call and source.count(call) == 1
                    and entry["range"]["byteOffset"] == dict(start=start, end=start+len(call))
                    and cap["text"] == text and cap["range"]["byteOffset"] == location, "wrong scan selection")
            positions.append((tag, *classify(analysis, panel, tag, location, files)))
    require((row["input"], row["output"], row["inputBytes"], row["outputBytes"]) ==
            (incoming.hexdigest(), outgoing.hexdigest(), read_bytes, written), "changed stream or metadata")
    return positions


def quality(positions):
    by_group = {k: Counter(correct=0, wrong=0, unresolved=0, failure=0, evidenceGap=0, limitExceeded=0)
                for k in ("all", "cross", "local", *EXPECTED)}
    reasons = Counter()
    for tag, status, scalar, interval, gap, why in positions:
        reasons.update(why)
        for group in ("all", EXPECTED[tag][4], tag):
            counts = by_group[group]
            counts.update(["records", status, "state." + scalar, "interval." + interval])
            if gap:
                counts["evidenceGap"] += 1
            if any("limit exceeded" in r for r in why):
                counts["limitExceeded"] += 1
    return dict(groups=by_group, reasons=reasons)


def compare(before, after):
    transitions = Counter()
    for a, b in zip(before, after, strict=True):
        require(a[0] == b[0], "different question")
        for k, label in enumerate(("status", "state", "interval", "evidenceGap", "reasons"), 1):
            if a[k] != b[k]:
                transitions[f"{a[0]}.{label} {a[k]} -> {b[k]}"] += 1
    return transitions


def distribution(ns, dense):
    stats = dict(medianMs=round(median(ns)/1e6, 3))
    if dense:
        stats["samplesNs"] = ns
    else:
        stats["p95Ms"] = round(sorted(ns)[math.ceil(.95*len(ns))-1]/1e6, 3)
    return stats


def summarize(packet, spec, paired):
    arms = list(POLICY) if paired else ["base"]
    require(packet["protocol"] == digest(encode(spec)) and packet["engines"]["base"] == BASE
            and set(packet["engines"]) == set(arms)
            and set(packet["observations"]) == set(CASES), "changed protocol, arms or sizes")
    measurements = {}
    results = {}
    for case in CASES:
        files = fixture(case)
        rows = packet["observations"][case]
        require(set(rows) == set(arms), "missing arm")
        work = spec["workloads"][case]
        results[case] = {}
        answers = {}
        for arm in arms:
            row = rows[arm]
            require(rows["base"]["input"] == row["input"], "different scanner streams")
            answers[arm] = replay(row, case, files, work)
            results[case][arm] = quality(answers[arm])
            measurements[case, arm] = []
        if paired:
            results[case]["changes"] = compare(answers["base"], answers["candidate"])
            results[case]["identicalOutput"] = rows["base"]["output"] == rows["candidate"]["output"]
    for trial, expected in zip(packet["trials"], plan(paired), strict=True):
        case, arm, i, times, observed = trial
        require((case, arm, i) == expected and observed == digest(encode(packet["observations"][case][arm])),
                "wrong trial or changed observation")
        require(all(type(v) is int and v > 0 for v in times.values()), "invalid measurement")
        if i < 0:
            require(set(times) == {"peakKiB"}, "expected independent RSS sample")
            results[case][arm].update(times)
        else:
            require(set(times) == set(PHASES) and times["total"] == times["scan"] + times["live"]
                    and times["live"] == sum(times[k] for k in PHASES[1:5]), "invalid timing split")
            measurements[case, arm].append(times)
    for (case, arm), trials in measurements.items():
        require(len(trials) == spec["workloads"][case]["rounds"], "missing samples")
        results[case][arm]["timing"] = {k: distribution([r[k] for r in trials], case in DENSE) for k in PHASES}
    return results


def verify(folder, paired):
    spec = protocol()
    require(spec == load(folder / "protocol.json"), "changed protocol")
    base = load(folder / "baseline.json")
    require(summarize(base, spec, False) == load(folder / "baseline-summary.json"), "changed baseline")
    if paired:
        packet = load(folder / "paired.json")
        require(packet["engines"]["base"] == base["engines"]["base"]
                and all(packet["observations"][k]["base"] == base["observations"][k]["base"]
                        for k in CASES), "baseline drift")
        require(summarize(packet, spec, True) == load(folder / "paired-summary.json"), "changed paired result")


def main():
    if sys.argv[1:2] == ["_one"]:
        tree, scanner, case, arm, i = sys.argv[2:]
        sys.stdout.buffer.write(encode(worker(Path(tree), scanner, case, arm, int(i) == -1)))
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "run", "verify"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("--base", type=Path)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--scanner", default="ast-grep")
    parser.add_argument("--baseline-only", action="store_true")
    args = parser.parse_args()
    if args.action == "freeze":
        args.folder.mkdir(parents=True, exist_ok=True)
        save(args.folder / "protocol.json", protocol())
    elif args.action == "run":
        require(args.base is not None, "specify trusted --base source tree")
        run(args.folder, args.base, args.candidate, args.scanner)
    else:
        verify(args.folder, not args.baseline_only)
        print("Verified source digests, streams, answer classifications, trial schedule and summaries.")


if __name__ == "__main__":
    main()
