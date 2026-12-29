"""Measure single-file edits on complete synthetic snapshots, with an independent answer check."""
import argparse
import gc
import hashlib
import json
import math
import platform
import sys
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import median
from time import perf_counter_ns

LANGUAGES = ("java", "py", "js")
SIZES = (8, 32, 128)
FACTS = ("state", "guards", "callers", "contexts")
VERSIONS = ("base", "noop", "unrelated", "caller", "callee", "offset", "restore")
ROUNDS = 4
POINTS = 4
INVENTORY_HASH = "127515bed69987603751a2d16e919fce21fd964e23270e82cb054ebd1fe63a7e"
Span = tuple[int, int]


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


@dataclass(frozen=True)
class Call:
    file: str
    span: Span
    arguments: tuple[Span, Span]
    guard: Span
    truth: bool
    width: int
    result: int


@dataclass(frozen=True)
class Point:
    file: str
    function: Span
    read: Span
    calls: tuple[Call, Call]
    selected: int

    def location(self, fact):
        if fact in ("callers", "contexts"):
            return self.file, *self.read
        call = self.calls[self.selected]
        return call.file, *(call.guard if fact == "guards" else call.arguments[0])


@dataclass
class Snapshot:
    language: str
    version: str
    files: dict[str, str]
    points: list[Point]


def _span(prefix, text):
    start = len(prefix.encode())
    return start, start + len(text.encode())


def _header(ext, owner):
    if ext == "java":
        return "// 布局\nclass " + owner + " {\n"
    if ext == "py":
        return "# 布局\n" + ("from Grid import " + ", ".join(
            f"size{i}" for i in range(POINTS)) + "\n" if owner in ("Panel", "Sheet") else "")
    imports = ", ".join(f"size{i}" for i in range(POINTS))
    return "// 布局\n" + ("import { " + imports + " } from './Grid';\n"
                       if owner in ("Panel", "Sheet") else "")


def _target(ext, i, sign):
    expr = f"r * 10 {sign} c"
    if ext == "py":
        return f"def size{i}(r, c):\n    value = {expr}\n    return value"
    if ext == "java":
        return f"static int size{i}(int r, int c) {{ int value = {expr}; return value; }}"
    return f"function size{i}(r, c) {{ let value = {expr}; return value; }}"


def _caller(ext, path, prefix, i, initial, pad, sign):
    test = "width > 4"
    if ext == "py":
        head = (f"def draw{i}():\n    width = {initial}\n    if {test}:\n"
                "        width = width - 1\n    return ")
    else:
        intro = "static int" if ext == "java" else "function"
        typ = "int" if ext == "java" else "let"
        head = (f"{intro} draw{i}() {{ {typ} width = {initial}; "
                f"if ({test}) {{ width = width - 1; }} return ")
    name = ("Grid." if ext == "java" else "") + f"size{i}("
    text = name + f"width, {pad})"
    left = prefix + head + name
    width = initial - int(initial > 4)
    call = Call(path, _span(prefix + head, text),
                (_span(left, "width"), _span(left + "width, ", str(pad))),
                _span(prefix + head.split(test)[0], test), initial > 4, width, 10 * width + sign * pad)
    return head + text + ("\n" if ext == "py" else "; }\n"), call


def snapshot(ext, size, version):
    caller_edit = version in {"caller", "callee", "offset"}
    target_edit = version in {"callee", "offset"}
    filler_edit = version == "unrelated" or caller_edit
    grid = "Grid." + ext
    files = {name + "." + ext: _header(ext, name) for name in ("Grid", "Panel", "Sheet")}
    if version == "offset":
        files["Sheet." + ext] += ("#" if ext == "py" else "//") + " 列宽\n"
    points = []
    for i in range(POINTS):
        minus = i == 0 and target_edit
        code = _target(ext, i, "-" if minus else "+")
        prefix = files[grid] + ("export " if ext == "js" else "")
        function = _span(prefix, code)
        read = _span(prefix + code[:code.rindex("value")], "value")
        files[grid] = prefix + code + "\n"
        calls = []
        for j, owner in enumerate(("Panel", "Sheet")):
            path = owner + "." + ext
            width = 8 if not i and not j and caller_edit else 2 + i + 2 * j
            text, call = _caller(ext, path, files[path], i, width, i + 1 + j, -1 if minus else 1)
            files[path] += text
            calls.append(call)
        points.append(Point(grid, function, read, tuple(calls), i % 2))

    for i in range(size - len(files)):
        owner = f"Extra{i:03}"
        text = _header(ext, owner)
        for j in range(2):
            n = 5 if not i and not j and filler_edit else 2
            name = f"extra{i}_{j}"
            if ext == "py":
                text += f"def {name}(w):\n    return w + {n}\n"
            elif ext == "java":
                text += f"static int {name}(int w) {{ return w + {n}; }}\n"
            else:
                text += f"function {name}(w) {{ return w + {n}; }}\n"
        files[owner + "." + ext] = text
    if ext == "java":
        files = {k: v + "}\n" for k, v in files.items()}
    return Snapshot(ext, version, files, points)


def inventory():
    versions = []
    for ext in LANGUAGES:
        for size in SIZES:
            previous = {}
            for version in VERSIONS:
                item = snapshot(ext, size, version)
                sources = {k: hashlib.sha256(v.encode()).hexdigest() for k, v in item.files.items()}
                versions.append(dict(language=ext, size=size, version=version, sources=sources,
                                     bytes=sum(len(v.encode()) for v in item.files.values()),
                                     changed=[k for k, v in sources.items() if previous.get(k) != v],
                                     points=[asdict(p) for p in item.points]))
                previous = sources
    return dict(rounds=ROUNDS, passes=3, facts=FACTS, versions=versions)


def _position(row):
    offset = row["byteOffset"]
    start, end = offset["start"], offset["end"]
    if type(start) is not int or type(end) is not int:
        raise ValueError("non-integer offset")
    return start, end


def project(answer, fact, point):
    """Use only the specified fact and the arithmetic/coordinates in the manifest."""
    file, a, b = point.location(fact)
    if answer["file"] != file or _position(answer) != (a, b):
        return "misaligned"
    row = answer["facts"][fact]
    if fact in {"guards", "contexts"} and _position(row) != (a, b):
        return "misaligned"
    if row["complete"] is not True or row["reasons"] != [] or row.get("assumptions"):
        return "unknown"
    call = point.calls[point.selected]
    if fact == "guards":
        exact = row["verdict"] == ("always-true" if call.truth else "always-false")
    elif fact == "state":
        if "value" not in row or row.get("kind") == "finite":
            return "unknown"
        exact = type(row["value"]) is int and row["value"] == call.width
    elif row["scope"] != "snapshot-direct":
        return "wrong"
    elif fact == "callers":
        expected = {(c.file, point.file, point.function, i, span)
                    for c in point.calls for i, span in enumerate(c.arguments)}
        actual = {(e["callerFile"], e["calleeFile"], _position({"byteOffset": e["calleeByteOffset"]}),
                   e["parameterIndex"], _position({"byteOffset": e["argumentByteOffset"]}))
                  for e in row["edges"]}
        exact = actual == expected and all(type(e["parameterIndex"]) is int for e in row["edges"])
    else:
        expected = {(c.file, c.span, c.result) for c in point.calls}
        actual = set()
        for context in row["contexts"]:
            if (context["complete"] is not True or context["reasons"] != []
                    or context["mayReach"] is not True or len(context["calls"]) != 1
                    or type(context.get("value")) is not int):
                return "wrong"
            site, = context["calls"]
            actual.add((site["file"], _position(site), context["value"]))
        exact = actual == expected
    return "exact" if exact else "wrong"


def _error(exc):
    return {"failure": f"{type(exc).__name__}: {exc}"}


def _read(view, item, fact):
    if isinstance(view, dict):
        return [view] * len(item.points)
    answers = []
    for p in item.points:
        try:
            answers.append(view.at(*p.location(fact), facts=fact))
        except Exception as exc:
            answers.append(_error(exc))
    return answers


def _measure(make, item, fact):
    start = perf_counter_ns()
    try:
        view = make()
    except Exception as exc:
        view = _error(exc)
    built = perf_counter_ns()
    first = _read(view, item, fact)
    ready = perf_counter_ns()
    repeat = [_read(view, item, fact) for _ in range(2)]
    end = perf_counter_ns()
    durations = dict(build=built-start, first=ready-built, throughFirst=ready-start,
                     repeats=end-ready, total=end-start)
    if any("failure" in answer for batch in (first, *repeat) for answer in batch):
        durations = None
    return view, first, repeat, durations


def _timing(values):
    if not values:
        return {"count": 0}
    return dict(count=len(values), p50Us=round(median(values) / 1000, 2),
                p95Us=round(sorted(values)[math.ceil(.95 * len(values)) - 1] / 1000, 2),
                sumMs=round(sum(values) / 1e6, 3))


def timings(samples):
    times = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for row in samples:
        # If a query raised, retain the case and omit both sides from timing.
        if not all(row["ns"].values()):
            continue
        for key in ("all", row["language"], str(row["size"]), row["version"]):
            for mode, durations in row["ns"].items():
                for phase, ns in durations.items():
                    times[key][mode][phase].append(ns)
    return {key: {mode: {phase: _timing(ns) for phase, ns in times[key][mode].items()}
                  for mode in ("cold", "updated")}
            for key in ("all", *LANGUAGES, *map(str, SIZES), *VERSIONS[1:])}


def _peak_kib():
    if not sys.platform.startswith("linux"):
        return None
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss


def run(fact, inspector):
    counts, diagnostics, samples = Counter(), [], []
    semantic = {"cold": Counter(), "updated": Counter()}
    unknowns = {"cold": Counter(), "updated": Counter()}

    def compare(label, before, after, key):
        for index, (a, b) in enumerate(zip(before, after, strict=True)):
            counts[label] += 1
            if a != b or a is None:
                counts[label + "Failed"] += 1
                diagnostics.append(dict(key=key, index=index, check=label, before=a, after=b))

    def identities(batch, key, label):
        hashes = []
        for index, row in enumerate(batch):
            if "failure" in row:
                diagnostics.append(dict(key=key, index=index, check=label, error=row["failure"]))
                hashes.append(None)
            else:
                hashes.append(_digest(row))
        return hashes

    def series(ext, size, trial):
        items = [snapshot(ext, size, name) for name in VERSIONS]
        base = items[0]
        try:
            view = inspector(base.files)
        except Exception as exc:
            view = _error(exc)
        key = [ext, size, trial, "base"]
        first = identities(_read(view, base, fact), key, "prime")
        saved = [(view, base, first)]
        for step, item in enumerate(items[1:]):
            key = [ext, size, trial, item.version]
            row = dict(language=ext, size=size, round=trial, version=item.version,
                       ns={}, hashes={}, verdicts={})
            order = ("cold", "updated") if (trial + step) % 2 else ("updated", "cold")
            row["order"] = order
            views = {}
            for mode in order:
                make = (lambda: inspector(item.files)) if mode == "cold" else (
                    lambda: view.updated(item.files))
                views[mode], answers, repeats, row["ns"][mode] = _measure(make, item, fact)
                hashes = identities(answers, key, mode)
                row["hashes"][mode] = hashes
                for batch in repeats:
                    compare(mode + "Repeat", hashes, identities(batch, key, mode), key)
                verdicts = []
                for index, (answer, point) in enumerate(zip(answers, item.points, strict=True)):
                    try:
                        status = project(answer, fact, point)
                    except (KeyError, TypeError, ValueError, IndexError) as exc:
                        status = "error"
                        if "failure" not in answer:
                            diagnostics.append(dict(key=key, index=index, check=mode, **_error(exc)))
                    if status in {"misaligned", "wrong"}:
                        diagnostics.append(dict(key=key, index=index, check=mode, result=status))
                    if status == "unknown":
                        data = answer["facts"][fact]
                        unknowns[mode].update(data.get("reasons") or ["no exact proof"])
                    verdicts.append(status)
                semantic[mode].update(verdicts)
                row["verdicts"][mode] = verdicts
            compare("pair", row["hashes"]["cold"], row["hashes"]["updated"], key)
            old, previous, hashes = saved[-1]
            compare("previous", hashes, identities(_read(old, previous, fact), key, "previous"), key)
            view = views["updated"]
            saved.append((view, item, row["hashes"]["updated"]))
            samples.append(row)
        for old, previous, hashes in saved:
            key = [ext, size, trial, previous.version]
            compare("history", hashes, identities(_read(old, previous, fact), key, "history"), key)

    for trial in range(ROUNDS):
        for ext in LANGUAGES:
            for size in (SIZES if trial % 2 == 0 else reversed(SIZES)):
                gc.collect()
                series(ext, size, trial)
    return dict(fact=fact, inventory=INVENTORY_HASH, counts=counts, semantic=semantic, unknowns=unknowns,
                diagnostics=diagnostics, timings=timings(samples), samples=samples,
                system=platform.system(), python=platform.python_version(), peakKiB=_peak_kib())


def compare_runs(before, after):
    if (before["inventory"] != INVENTORY_HASH or after["inventory"] != INVENTORY_HASH
            or before["fact"] != after["fact"]):
        raise ValueError("different protocol or fact")
    changes = []
    for a, b in zip(before["samples"], after["samples"], strict=True):
        key = ("language", "size", "round", "version", "order")
        if any(a[k] != b[k] for k in key):
            raise ValueError("different snapshot order")
        for mode in ("cold", "updated"):
            for i, (old, new) in enumerate(zip(a["hashes"][mode], b["hashes"][mode], strict=True)):
                if old != new or old is None:
                    changes.append(dict(key=[a[k] for k in key], mode=mode, index=i,
                                        old=a["verdicts"][mode][i], new=b["verdicts"][mode][i]))
    return changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--inventory", action="store_true")
    action.add_argument("--fact", choices=FACTS)
    action.add_argument("--compare", nargs=2, type=Path)
    args = parser.parse_args()
    manifest = inventory()
    if _digest(manifest) != INVENTORY_HASH:
        parser.error("input manifest changed")
    if args.inventory:
        print(json.dumps(manifest, sort_keys=True, separators=(",", ":")), end="")
    elif args.compare:
        changes = compare_runs(*(json.loads(f.read_bytes()) for f in args.compare))
        print(json.dumps(dict(changes=changes), indent=2))
    else:
        from jstring import Inspector
        report = run(args.fact, Inspector)
        print(json.dumps(report, sort_keys=True, indent=2))
        return int(bool(report["diagnostics"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
