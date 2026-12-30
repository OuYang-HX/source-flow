"""Paired review of fixed drawing captures with a growing explicit source map."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import cProfile
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import shutil
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns

BASE = "50f69f18cfe3e2824eaeaf7acba64dadad02a481bd8805e2987661ccd8a661a8"
LOCK = "0caa29ab7f1adabb3bb0fb566163dc36f39aad4c9148201f13598e0d5e9f2d00"
SIZES = (10, 100, 500)
LANG = {"java": "Java", "ts": "TypeScript", "py": "Python"}
VERSIONS = ("same",) + tuple(action + "-" + ext for action in ("other", "called") for ext in LANG)
CELLS = tuple(f"{size}/{change}" for size in SIZES for change in VERSIONS)
ROUNDS = 2 * len(CELLS)
RULES = "---\n".join(
    f"id: drawing-{ext}\nlanguage: {label}\nseverity: info\n"
    "message: Observe the displayed label\nrule:\n  pattern: 'caption($TITLE)'\n"
    for ext, label in LANG.items()
).encode()


def _bytes(obj):
    return (json.dumps(obj, sort_keys=True, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()


def _sha(raw):
    return sha256(raw).hexdigest()


def _check(ok, msg):
    if not ok:
        raise ValueError(msg)


def _save(out, key, value):
    with (out / (key + ".json")).open("xb") as f:
        f.write(_bytes(value))


def _site(string, token):
    start = string.encode().rindex(token.encode())
    return [start, start + len(token.encode())]


def _render(ext):
    java = ext == "java"
    py = ext == "py"
    folder = ext + "/"
    file = folder + ("Panel.java" if java else "panel." + ext)
    src = folder + ("Ink.java" if java else "ink." + ext)
    helper, stamp = ("Ink.tag", "Ink.STAMP") if java else ("edge", "STAMP")
    head = {
        "java": "class Panel {\n  static void caption(String line) {}\n  static void draw(String note) {\n",
        "ts": 'import {tag as edge, STAMP} from "./ink";\nfunction caption(line: string): void {}\n'
        "export function draw(note: string): void {\n",
        "py": "from ink import tag as edge, STAMP\n\ndef caption(line):\n    pass\n\ndef draw(note):\n",
    }[ext]
    decl = "String " if java else "" if py else "const "
    end = "\n" if py else ";\n"
    s = head
    labels = []

    def bind(name, expression):
        nonlocal s
        s += "    " + decl + name + " = " + expression + end

    def emit(expr, role, expected):
        nonlocal s
        line = "caption(" + expr + ")"
        s += "    " + line + end
        labels.append(
            dict(
                file=file,
                language=LANG[ext].lower(),
                rule="drawing-" + ext,
                match=_site(s, line),
                span=_site(s, expr),
                line=s.count("\n"),
                role=role,
                expected=expected,
                origin=src if role in {"called", "shared"} else None,
            )
        )

    bind("paper", '"格"')
    bind("sheet", "paper")
    bind("streak", helper + '("框")')
    bind("echo", "streak")
    bind("mark", stamp)
    emit(helper + '("圆")', "called", "圆")
    emit("streak", "called", "框")
    emit(helper + '("景") + "页"', "called", "景页")
    emit("echo", "called", "框")
    emit('"边"', "stable", "边")
    emit("paper", "stable", "格")
    emit("sheet", "stable", "格")
    emit('paper + "线"', "stable", "格线")
    emit(stamp, "shared", "底")
    emit('mark + "色"', "shared", "底色")
    emit("note", "open", None)
    emit('"注" + note', "open", None)
    s += "  }\n}\n" if java else "" if py else "}\n"
    bundle = {
        "java": 'class Ink {\n  static final String STAMP = "底";\n'
        '  static String tag(String part) { return "墨" + part; }\n}\n',
        "ts": 'export const STAMP = "底";\nexport const tag = (part: string) => "墨" + part;\n',
        "py": 'STAMP = "底"\n\ndef tag(part):\n    return "墨" + part\n',
    }[ext]
    return {file: s, src: bundle}, labels


def _support(ext, i):
    name = "Swatch" + str(i).zfill(4)
    file = ext + "/" + name + "." + ext
    value = "样" + str(i).zfill(4)
    text = {
        "java": "class " + name + ' { static final String TONE = "' + value + '"; }\n',
        "py": 'TONE = "' + value + '"\n',
        "ts": 'export const TONE = "' + value + '";\n',
    }[ext]
    return file, text


def inputs():
    """Reference bytes for every side. Only a single literal changes on each edit."""
    sources, labels, changes = {}, [], {}
    for ext in LANG:
        files, items = _render(ext)
        sources.update(files)
        labels.extend(items)
        src = items[0]["origin"]
        changes["called-" + ext] = (src, sources[src].replace("墨", "彩"))
        name, text = _support(ext, 0)
        sources[name] = text
        changes["other-" + ext] = (name, text.replace("样", "稿"))
    for i in range(1, 1 + max(SIZES) - len(sources)):
        name, text = _support(tuple(LANG)[(i - 1) % 3], i)
        sources[name] = text
    base = {}
    for n in SIZES:
        base[str(n)] = list(sources)[:n]
    return dict(sources=sources, selection=base, changes=changes, positions=labels)


def _sides(packet, key, reverse=False):
    n, version = key.split("/")
    names = packet["selection"][n]
    if reverse:
        names = names[::-1]
    old = {k: packet["sources"][k].encode() for k in names}
    new = old.copy()
    edited = []
    if version != "same":
        file, text = packet["changes"][version]
        new[file] = text.encode()
        edited = [file]
    return old, new, edited


def expected(packet, key):
    tag = key.split("/")[1]
    rows = []
    for row in packet["positions"]:
        role, value = row["role"], row["expected"]
        changed = role == "called" and tag == "called-" + row["file"].split(".")[-1]
        prior = "墨" + value if role == "called" else value
        current = "彩" + value if changed else prior
        status = "unresolved" if role == "open" else "impacted" if changed else "unchanged"
        rows.append(dict(row, prior=prior, current=current, status=status))
    return rows


def schedule():
    for r in range(-1, ROUNDS):
        offset = max(r, 0) // 2
        cells = CELLS[offset:] + CELLS[:offset]
        reverse = r >= 0 and r % 2 == 1
        for key in cells[::-1] if reverse else cells:
            yield [r, key, reverse]


def _manifest():
    packet = inputs()
    cells = {}
    for key in CELLS:
        old, new, edited = _sides(packet, key)
        wanted = expected(packet, key)
        _check(len(old) == len(new) == int(key.split("/")[0]), "incorrect inventory")
        _check([k for k in old if old[k] != new[k]] == edited, "not a one-file edit")
        _check(all(old[r["file"]] == new[r["file"]] for r in wanted), "changed observation location")
        cells[key] = dict(
            files=len(old),
            bytes=sum(map(len, old.values())),
            headBytes=sum(map(len, new.values())),
            languageFiles=Counter(p.rsplit(".", 1)[-1] for p in old),
            changed=edited,
            counts=Counter(r["status"] for r in wanted),
            oracle=_sha(_bytes(wanted)),
        )
    return dict(
        engine=BASE,
        rounds=ROUNDS,
        warmup=1,
        inputs=_sha(_bytes(packet)),
        rules=_sha(RULES),
        cells=cells,
        order=_sha(_bytes(list(schedule()))),
        scanner="ast-grep 0.51.4",
        primary="paired",
        control="mapped",
        timing="ns",
        p95="nearest rank",
    )


def manifest():
    m = _manifest()
    _check(_sha(_bytes(m)) == LOCK, "changed PR-scale panel")
    return m


def freeze(out):
    spec = manifest()
    out.mkdir(parents=True, exist_ok=False)
    p = inputs()
    _save(out, "manifest", spec)
    _save(out, "inputs", p)
    _save(out, "labels", {k: expected(p, k) for k in CELLS})
    _save(out, "schedule", list(schedule()))
    (out / "drawing.yml").write_bytes(RULES)
    return spec


def _span(obj):
    span = obj["range"]["byteOffset"]
    return [span["start"], span["end"]]


def _scan(exe, pack, sources):
    with TemporaryDirectory() as td:
        root = Path(td)
        for name, raw in sources.items():
            file = root / name
            file.parent.mkdir(exist_ok=True)
            file.write_bytes(raw)
        scan = [
            exe,
            "scan",
            "--rule",
            str(pack),
            "--json=stream",
            "--threads",
            "1",
            "--no-ignore",
            "global",
            "--no-ignore",
            "parent",
            ".",
        ]
        start = perf_counter_ns()
        data = subprocess.run(scan, cwd=root, capture_output=True, timeout=60, check=True)
        ns = perf_counter_ns() - start
        _check(not data.stderr, "unexpected scanner diagnostics")
    return [json.loads(line) for line in data.stdout.splitlines()], ns


def _normalized(rows):
    return sorted(rows, key=lambda row: (row["file"], _span(row)))


def _source_name(path):
    return path.replace("\\", "/").removeprefix("./")


def _check_scan(packet, key, rows):
    wanted = expected(packet, key)
    _check(len(rows) == len(wanted), "missing or extra captures")
    sources = _sides(packet, key)[1]
    by_site = {(row["file"], *row["span"]): row for row in wanted}
    for hit in rows:
        file = _source_name(hit["file"])
        arg = hit["metaVariables"]["single"]["TITLE"]
        row = by_site.pop((file, *_span(arg)))
        _check(
            hit["ruleId"] == row["rule"]
            and hit["language"].lower() == row["language"]
            and _span(hit) == row["match"],
            "unexpected capture",
        )
        for item in (hit, arg):
            lo, hi = _span(item)
            _check(sources[file][lo:hi] == item["text"].encode(), "wrong source span")
    _check(not by_site, "incomplete scan")


def _raw(obj):
    return json.dumps(
        obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode()


def _call(args, review, pages):
    before, after, records, options = args
    stats = {}
    start = perf_counter_ns()
    report = review(before, after, records, stats=stats, **options)
    split = perf_counter_ns()
    items = list(pages(report))
    end = perf_counter_ns()
    body = dict(report=report, stats=stats, pages=[s.decode() for s in items])
    return body, dict(review=split - start, pages=end - split, combined=end - start)


def _args(snapshot, key, rev, mode):
    before, after, head_records, base_records = snapshot[key, rev]
    kwargs = dict(captures="TITLE", include_values=True)
    if mode == "paired":
        kwargs["before_records"] = base_records
    return before, after, head_records, kwargs


def _work(packet, hits):
    normalized = {key: _normalized(rows) for key, rows in hits.items()}
    result = {}
    for key in CELLS:
        original = normalized[key.split("/")[0] + "/same"]
        for reverse in (False, True):
            before, after, _ = _sides(packet, key, reverse)
            head = normalized[key]
            result[key, reverse] = (
                before,
                after,
                head[::-1] if reverse else head,
                original if reverse else original[::-1],
            )
    return result


def _store(bodies, payload):
    raw = _raw(payload)
    key = _sha(raw)
    if key not in bodies:
        bodies[key] = json.loads(raw)
    return key


def _profile(args, review):
    p = cProfile.Profile()
    before, after, rows, kwargs = args
    p.enable()
    try:
        report = review(before, after, rows, stats={}, **kwargs)
    finally:
        p.disable()
    # Source file names here are analyzer module basenames only.
    entries = []
    for item in p.getstats():
        code = item.code
        if isinstance(code, str):
            continue
        file = Path(code.co_filename)
        if file.parent.name != "jstring":
            continue
        entries.append(
            dict(
                module=file.name,
                method=code.co_name,
                line=code.co_firstlineno,
                calls=item.callcount,
                totalNs=round(item.totaltime * 1e9),
                selfNs=round(item.inlinetime * 1e9),
            )
        )
    return dict(
        reportSha=_sha(_raw(report)),
        ranked=sorted(entries, key=lambda x: -x["totalNs"])[:24],
        own=sorted(entries, key=lambda x: -x["selfNs"])[:15],
    )


def _side(side, truth, wanted, source):
    data = dict(location=True, evidence=True, value=True, definition=True)
    data["location"] = (
        side["language"] == truth["language"]
        and side["line"] == truth["line"]
        and _span({"range": side}) == truth["span"]
        and _span({"range": {"byteOffset": side["matchByteOffset"]}}) == truth["match"]
    )
    if wanted is None:
        data["value"] = side["kind"] == "unknown" and side["values"] == [] and bool(side["reason"])
    else:
        data["value"] = side["kind"] == "constant" and side["values"] == [wanted] and side["reason"] is None
    proof = side["explanation"]
    steps = proof["steps"]
    if wanted is not None:
        data["evidence"] = bool(steps) and proof["truncated"] is False
    origin = truth["origin"]
    found = False
    for step in steps:
        file = step.get("file")
        if file is None:
            continue
        lo, hi = _span({"range": step})
        if (
            file not in source
            or not 0 <= lo < hi <= len(source[file])
            or step["line"] != 1 + source[file][:lo].count(b"\n")
        ):
            data["evidence"] = False
            continue
        if origin == file:
            token = ('"' + wanted[0] + '"').encode()
            if token in source[file][lo:hi]:
                found = True
    data["definition"] = origin is None or found
    return data


def _target(item):
    return (
        item["file"],
        item["ruleId"],
        item["capture"],
        *_span({"range": item.get("after") or item["before"]}),
    )


def _canonical(result):
    rows = result["report"]["items"]
    return _sha(_raw([sorted(rows, key=_target), result["stats"]]))


def audit(packet, key, mode, body):
    report = body["report"]
    old, new, changed = _sides(packet, key)
    rows = report["items"]
    counts = Counter()
    by_language = defaultdict(Counter)
    problems = []

    def note(test, name):
        if not test:
            problems.append(name)

    note(
        report["schemaVersion"] == 1 and report["mode"] == mode and report["changedFiles"] == changed,
        "header",
    )
    note(not report["sourceErrors"] and not report["mappingLimited"], "source or mapping limitation")
    note(
        report["summary"]
        == dict(
            total=len(rows),
            needsReview=sum(r["needsReview"] for r in rows),
            byStatus=dict(Counter(r["status"] for r in rows)),
        ),
        "summary",
    )
    todo = {(t["file"], t["rule"], "TITLE", *t["span"]): t for t in expected(packet, key)}
    for item in rows:
        if "before" not in item or "after" not in item:
            counts["unpaired"] += 1
            continue
        label = todo.pop(_target(item), None)
        if label is None:
            counts["unexpected"] += 1
            continue
        expected_status = label["status"]
        got = item["status"]
        keep = item["needsReview"] is True
        note(keep == (got != "unchanged"), "status contradicts retention")
        note(bool(item["reasons"]) == keep, "review reason")
        sides = [
            _side(item[name], label, val, src)
            for name, val, src in (("before", label["prior"], old), ("after", label["current"], new))
        ]
        role = label["role"]
        via = label["origin"] is not None
        status = got == expected_status
        both = {k: all(x[k] for x in sides) for k in sides[0]}
        affected = expected_status == "impacted"
        stable = expected_status == "unchanged"
        guard = expected_status == "unresolved"
        metrics = dict(
            sites=1,
            retained=int(keep),
            exact=int(not guard),
            exactValues=int(not guard and both["value"]),
            exactStatus=int(not guard and status),
            wrongPosition=int(not both["location"]),
            evidenceGap=int(not both["evidence"]),
            sourcePairs=int(via),
            sourceGaps=int(not both["definition"]),
            affected=int(affected),
            identified=int(affected and got == "impacted"),
            affectedRetained=int(affected and keep),
            affectedDropped=int(affected and not keep),
            stable=int(stable),
            falseImpact=int(stable and got == "impacted"),
            extraReview=int(stable and keep),
            stableUnknown=int(stable and got == "unresolved"),
            guards=int(guard),
            guarded=int(guard and status and keep and both["value"]),
            guardDropped=int(guard and not keep),
            exactFullyChecked=int(not guard and status and all(both.values())),
        )
        counts.update(metrics)
        by_language[label["language"]].update(metrics)
        if not status or not all(both.values()):
            problems.append(
                dict(
                    file=label["file"],
                    line=label["line"],
                    role=role,
                    expected=expected_status,
                    actual=got,
                    checked=both,
                )
            )
    counts["missing"] = len(todo)
    pages = [json.loads(data) for data in body["pages"]]
    reported = [(_target(r), r["status"]) for r in rows if r["needsReview"]]
    delivered = []
    for page in pages:
        note(page["offset"] == len(delivered), "page gap")
        delivered.extend((_target(r), r["status"]) for r in page["items"])
        note(page["omitted"] == len(reported) - len(delivered), "omission mismatch")
    note(bool(pages) and reported == delivered, "wrong context retention")
    stats = body["stats"]
    note(stats["beforeEvaluated"] == 36 and stats["afterEvaluated"] + stats["reused"] == 36, "accounting")
    return dict(
        counts=dict(counts),
        languages=dict(by_language),
        issues=problems,
        stats=stats,
        contextItems=len(delivered),
        contextPages=len(pages),
        reportBytes=len(_raw(report)),
        pageBytes=sum(len(p.encode()) for p in body["pages"]),
        fingerprint=_canonical(body),
    )


def _q(series):
    data = sorted(series)
    _check(bool(data) and all(type(v) is int and v >= 0 for v in data), "bad timings")
    return dict(
        n=len(data),
        minimum=data[0],
        median=median(data),
        p95=data[(95 * len(data) + 99) // 100 - 1],
        maximum=data[-1],
    )


def _grades(packet, bodies, times, mapped, profiles):
    measurements = defaultdict(lambda: defaultdict(list))
    ids = defaultdict(set)
    seen = set()
    scores = {}
    for (r, key, back), trial in zip(schedule(), times, strict=True):
        _check(trial["step"] == [r, key, back], "changed trial order")
        ref = trial["raw"]
        ids[key, "paired"].add(ref)
        seen.add(ref)
        if r >= 0:
            for phase in ("review", "pages", "combined"):
                measurements[key][phase].append((back, trial["ns"][phase]))
            _check(
                trial["ns"]["review"] + trial["ns"]["pages"] == trial["ns"]["combined"], "clock mismatch"
            )
    _check(set(mapped) == set(CELLS), "incomplete mapped arm")
    for key, pair in mapped.items():
        _check(len(pair) == 2, "missing mapped orientation")
        for ref in pair:
            ids[key, "mapped"].add(ref)
            seen.add(ref)
    _check(
        set(bodies) == seen and all(_sha(_raw(data)) == k for k, data in bodies.items()), "response digest"
    )
    results = {}
    for key in CELLS:
        row = dict(ns={}, repeatVariants={})
        for orientation in (False, True):
            variants = {r["raw"] for r in times if r["step"][1:] == [key, orientation]}
            row["repeatVariants"]["reverse" if orientation else "forward"] = len(variants)
        for phase, pairs in measurements[key].items():
            row["ns"][phase] = dict(
                all=_q([v for _, v in pairs]),
                forward=_q([v for b, v in pairs if not b]),
                reverse=_q([v for b, v in pairs if b]),
            )
        fingerprints = set()
        for mode in ("paired", "mapped"):
            hashes = sorted(ids[key, mode])
            for digest in hashes:
                if digest not in scores:
                    scores[digest] = audit(packet, key, mode, bodies[digest])
                fingerprints.add(scores[digest]["fingerprint"])
            row[mode] = dict(
                raw=hashes,
                checks=scores[hashes[0]]["counts"],
                stats=scores[hashes[0]]["stats"],
                issues=sum(len(scores[h]["issues"]) for h in hashes),
            )
        row["equivalent"] = len(fingerprints) == 1 and max(row["repeatVariants"].values()) == 1
        if key in profiles:
            row["profileStable"] = profiles[key]["reportSha"] in {
                _sha(_raw(bodies[k]["report"])) for k in ids[key, "paired"]
            }
        results[key] = row
    return dict(cells=results, scores=scores)


def _profile_keys():
    return [k for k in CELLS if "/called-" in k]


def run(out):
    from evaluation.cwe.replay import engine_digest
    from jstring.review import review
    from jstring.review_context import context_pages

    _check(engine_digest() == BASE, "use the original batchesengine")
    spec = manifest()
    out.mkdir(parents=True, exist_ok=False)
    exe = shutil.which(os.environ.get("AST_GREP", "ast-grep"))
    _check(
        exe and subprocess.check_output([exe, "--version"], timeout=15).strip() == b"ast-grep 0.51.4",
        "expected the pinned scanner",
    )
    _save(out, "manifest", spec)
    _save(
        out,
        "environment",
        dict(
            python=platform.python_version(),
            system=platform.system(),
            machine=platform.machine(),
            engine=BASE,
            protocol=_sha(Path(__file__).read_bytes()),
            scanner=_sha(Path(exe).read_bytes()),
            cpus=len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None,
        ),
    )
    packet = inputs()
    hits, scan_times = {}, {}
    with TemporaryDirectory() as folder:
        rules = Path(folder) / "rules.yml"
        rules.write_bytes(RULES)
        for key in CELLS:
            records, ns = _scan(exe, rules, _sides(packet, key)[1])
            hits[key] = records
            scan_times[key] = ns
    _save(out, "hits", hits)
    _save(out, "scans", scan_times)
    for key, records in hits.items():
        _check_scan(packet, key, records)
    snapshot = _work(packet, hits)
    bodies, times = {}, []
    with (out / "timings.ndjson").open("xb") as f:
        for step in schedule():
            _, key, rev = step
            body, parts = _call(_args(snapshot, key, rev, "paired"), review, context_pages)
            record = dict(step=step, ns=parts, raw=_store(bodies, body))
            f.write(_raw(record) + b"\n")
            times.append(record)
    mapped = {}
    for key in CELLS:
        mapped[key] = []
        for reverse in (False, True):
            body, _ = _call(_args(snapshot, key, reverse, "mapped"), review, context_pages)
            mapped[key].append(_store(bodies, body))
    _save(out, "mapped", mapped)
    with (out / "answers.json").open("xb") as f:
        f.write(_raw(bodies) + b"\n")
    profiles = {k: _profile(_args(snapshot, k, False, "paired"), review) for k in _profile_keys()}
    _save(out, "profiles", profiles)
    _check(engine_digest() == BASE and spec == manifest(), "analysis or input changed")
    summary = _grades(packet, bodies, times, mapped, profiles)
    _save(out, "summary", summary)
    return _brief(summary)


def _brief(summary):
    cells = summary["cells"]
    return dict(
        summary=_sha(_bytes(summary)),
        cells=len(cells),
        issues=sum(len(s["issues"]) for s in summary["scores"].values()),
        unstable=[k for k, v in cells.items() if not v["equivalent"] or not v.get("profileStable", True)],
    )


def verify(out):
    def read(key):
        return json.loads((out / (key + ".json")).read_bytes())

    _check(_bytes(read("manifest")) == _bytes(manifest()), "different registration")
    env = read("environment")
    _check(
        env["protocol"] == _sha(Path(__file__).read_bytes()) and env["engine"] == BASE,
        "different measurement",
    )
    packet, hits = inputs(), read("hits")
    _check(hits.keys() == set(CELLS) == read("scans").keys(), "missing original hits")
    for key, records in hits.items():
        _check_scan(packet, key, records)
    trials = [json.loads(line) for line in (out / "timings.ndjson").read_bytes().splitlines()]
    profiles = read("profiles")
    _check(set(profiles) == set(_profile_keys()), "missing profile evidence")
    regenerated = _grades(packet, read("answers"), trials, read("mapped"), profiles)
    _check(_bytes(regenerated) == _bytes(read("summary")), "different summary")
    return _brief(regenerated)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("freeze", "run", "verify"))
    p.add_argument("directory", type=Path)
    args = p.parse_args()
    result = {"freeze": freeze, "run": run, "verify": verify}[args.action](args.directory)
    print(_bytes(result).decode().strip())


if __name__ == "__main__":
    main()
