"""Compare immutable term and statement anchors and verify the actual CLI stream."""
from collections import Counter
from contextlib import chdir
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from jstring import Request
from jstring.cli import _local_paths
from jstring.languages import grammar
from tree_sitter import Parser

from . import fact_cost as cost, finite_positions, palette_probe, tint_grading, tint_probe as tint, wire_cost
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "azurite"
GENERATOR = "689fa808e25114fe1c35fb0735651ba76125d4159139806693efa6d4f80daff8"
REGISTERED = "3fb7f2dfa34b27393e931fac3e441f1b4957b8113b20159d48ad7a069ac68c5a"
FACT, OPTIONS = tint.FACT, tint.OPTIONS
RULES = {**tint.RULES, "outer-sql": "statement"}
_MODES = ("term", "statement")
_NAMES = {kind: name for name, kind in RULES.items()}


def _outer(source):
    """Use the entire unaliased single statement, without a terminator."""
    data = source.encode()
    left = re.match(rb"[ \t\r\n\f]*", data).end()
    right = len(data.rstrip(b" \t\r\n\f").removesuffix(b";").rstrip(b" \t\r\n\f"))
    _check(left < right and re.match(rb"select\b", data[left:right], re.I), "expected SELECT")
    return left, right


def boards():
    from . import azurite_cases
    path = HERE / "results" / "azurite_cases" / "registration.json"
    _check(digest(HERE / "azurite_cases.py") == GENERATOR and digest(path) == REGISTERED
           and _json(read(path)) == _json(azurite_cases.registration()), "changed registration")
    fresh = azurite_cases.frozen()
    _check(Counter((c["group"], c["split"]) for c in fresh) ==
           {(name, split): count for name, x, y in (("regular", 48, 16), ("protection", 12, 4))
            for split, count in (("calibration", x), ("holdout", y))}, "different exercises")
    cases = []
    for c in tint.boards():
        left, right = _outer(c["source"])
        cases.append(dict(c, selectStart=left, selectEnd=right, cohort="history", split=c["group"]))
    for c in fresh:
        _check((c["selectStart"], c["selectEnd"]) == _outer(c["source"]) and
               c["language"] == "sql" and c["guard"] == (c["group"] == "protection"),
               "invalid new selection")
        cases.append(dict(c, cohort="fresh"))
    _check(len(cases) == len({c["id"] for c in cases}) == 294, "missing or duplicate exercise")
    return cases


def _job(c, i):
    return dict(file=f"Card{i:04}.sql", id=c["id"], source=c["source"],
                start=c["selectStart"], end=c["selectEnd"])


def _direct(c, mode):
    return (c["start"], c["end"]) if mode == "term" else (c["selectStart"], c["selectEnd"])


def _hit(c, mode, points):
    spans = points[c["id"]][mode]
    return list(_direct(c, mode)) in spans and (mode == "term" or len(spans) == 1)


def _points(cases):
    parser = Parser(grammar("sql"))
    points = {}
    for c in cases:
        found = {k: [] for k in _MODES}
        pending = [parser.parse(c["source"].encode()).root_node]
        while pending:
            node = pending.pop()
            if node.type in found:
                found[node.type].append(list(node.byte_range))
            pending.extend(node.named_children)
        points[c["id"]] = {k: sorted(v) for k, v in found.items()}
    return points


def _capture(cases, points):
    answers = {}
    for c in cases:
        modes = [mode for mode in _MODES if _hit(c, mode, points)]
        if modes:
            jobs = [Request(c["file"], *_direct(c, mode), FACT, OPTIONS) for mode in modes]
            answers[c["id"]] = dict(zip(modes, palette_probe._execute(c, jobs), strict=True))
    return dict(anchors=points, answers=answers)


def legacy(packet):
    return {k: packet[k] for k in ("anchors", "answers")}


def _stream(files, data, explicit=False):
    argv = ["decide", *files]
    if not explicit:
        argv.extend(["--ast-grep", FACT, "--contract", json.dumps(OPTIONS)])
    out = BytesIO()
    duration = wire_cost._run(argv, data, out, None)
    rows = [json.loads(r) for r in out.getvalue().splitlines()]
    _check([r["line"] for r in rows] == list(range(1, len(rows)+1)), "out of order")
    return [r["decision"] for r in rows], duration


def _live(cases, binary, baseline):
    from evaluation.cwe import grammars
    with TemporaryDirectory() as tmp:
        temp = Path(tmp).resolve()
        root = temp / "inputs"
        root.mkdir()
        files = {}
        points = {c["id"]: {k: [] for k in _MODES} for c in cases}
        for i, c in enumerate(cases):
            name = _job(c, i)["file"]
            files[name] = c
            (root / name).write_bytes(c["source"].encode())
        pack = temp / "anchors.yml"
        pack.write_bytes(finite_positions.render(RULES))
        command = [str(Path(binary).resolve()), "scan", *grammars.arguments("sql", temp),
                   "--rule", str(pack), "--json=stream", "--threads", "1",
                   "--no-ignore", "global", "--no-ignore", "parent", "."]
        result = subprocess.run(command, cwd=root, capture_output=True, check=True, timeout=90)
        raw, selected = [], {}
        for line in result.stdout.splitlines():
            row = json.loads(line)
            name = row["file"].replace("\\", "/").removeprefix("./")
            mode = RULES[row["ruleId"]]
            c = files[name]
            where = finite_positions.experiment._span(row, c["source"].encode())
            _check(row["language"] == "sql" and list(where) not in points[c["id"]][mode],
                   "invalid selector record")
            points[c["id"]][mode].append(list(where))
            if mode == "statement":
                raw.append(line)
                selected[name, tuple(where)] = len(raw)-1
        for pair in points.values():
            for spans in pair.values():
                spans.sort()
        packet = _capture(cases, points)
        if not baseline:
            from .tint_study import selector_terms
            _check(selector_terms(cases) == {k:v["term"] for k,v in points.items()},
                   "different selector terms")
            with chdir(root):
                replies, _ = _stream(list(files), b"\n".join(raw)+b"\n")
            _check(len(replies) == len(raw), "dropped match")
            seen = {}
            for name, c in files.items():
                if _hit(c, "statement", points):
                    i = selected[name, _direct(c, "statement")]
                    item = _local_paths(replies[i], {name: c["file"]})
                    seen[c["id"]] = item
                    _check(_json(item) == _json(packet["answers"][c["id"]]["statement"]),
                           "different direct CLI decision")
            packet["transport"] = dict(rows=len(raw), decisions=cost._digest(seen))
        return packet


def capture(binary, *, baseline=False):
    return _live(boards(), binary, baseline)


def _observe(c, mode, item):
    start, end = _direct(c, mode)
    if item["reason"] in {"invalid_input", "invalid_source"}:
        _check(item["answer"] is None and item["diagnostics"], "missing location diagnostic")
        return dict(reason=item["reason"])
    f = palette_probe._fact(dict(c, start=start, end=end), item, FACT)
    if item["reason"] != "solved":
        _check(f is None or not f["complete"], "false completion")
        return dict(reason=item["reason"])
    value = f["value"]
    _check(f["complete"] is True and not f["reasons"] and not item["diagnostics"] and
           f["rowCount"] == 1 and f["filterTruth"] == "absent" and f["assumptions"] == OPTIONS and
           ((value is None and f["kind"] == "null") or (type(value) is int and f["kind"] == "integer")),
           "invalid closed scalar")
    for role, lo, hi in (("statement", c["selectStart"], c["selectEnd"]),
                         ("projection", c["start"], c["end"])):
        evidence = [e for e in f["evidence"] if e["role"] == role]
        _check(len(evidence) == 1 and evidence[0]["file"] == c["file"] and
               _json(evidence[0]["byteOffset"]) == _json(dict(start=lo, end=hi)), "incorrect " + role)
        palette_probe._span(c, evidence[0])
    return dict(reason=item["reason"], value=value)


def _summary(rows):
    result = dict(size=len(rows))
    for k in ("before", "after"):
        counts = Counter(r[k] for r in rows)
        result[k] = {name: counts[name] for name in ("missed", "exact", "wrong", "unresolved", "refused")}
        _check(sum(result[k].values()) == len(rows), "different denominator")
    result["gained"] = sum(r["after"] == "exact" and r["before"] != "exact" for r in rows)
    result["lost"] = sum(r["before"] in {"exact", "refused"} and r["before"] != r["after"] for r in rows)
    result["newlyWrong"] = sum(r["after"] == "wrong" and r["before"] != "wrong" for r in rows)
    result["locatedLater"] = sum(r["after"] != "missed" and r["before"] == "missed" for r in rows)
    result["noLongerLocated"] = sum(r["before"] != "missed" and r["after"] == "missed" for r in rows)
    return result


def _score(cases, packet):
    points, answers = packet["anchors"], packet["answers"]
    _check(set(packet) == {"anchors", "answers", "transport"} and
           points.keys() == {c["id"] for c in cases}, "different cases")
    solver = _points(cases)
    seen, rows, delta = {}, [], {}
    for c in cases:
        key = c["id"]
        anchors = points[key]
        _check(set(anchors) == set(_MODES), "wrong selector")
        for kind, spans in anchors.items():
            _check(spans == sorted(spans) and len(set(map(tuple, spans))) == len(spans), "repeated hit")
            for a, b in spans:
                _check(type(a) is type(b) is int and 0 <= a < b <= len(c["source"].encode()), "bad hit")
        if solver[key] != anchors:
            delta[key] = dict(solver=solver[key], selector=anchors)
        modes = {m for m in _MODES if _hit(c, m, points)}
        _check(set(answers.get(key, {})) == modes and (key in answers) == bool(modes), "missing selection")
        row = {k:c[k] for k in ("id", "cohort", "split", "group")}
        for mode, arm in zip(_MODES, ("before", "after"), strict=True):
            item = answers[key][mode] if mode in modes else None
            if mode == "statement" and item is not None:
                seen[key] = item
            obs = None if item is None else _observe(c, mode, item)
            row[arm] = tint_grading._grade(c, obs)
            row[arm+"Reason"] = "missed" if obs is None else obs["reason"]
            if row[arm] == "refused" and obs["reason"] in {"invalid_input", "invalid_source"}:
                row[arm] = "wrong"
        rows.append(row)
    _check(answers.keys() <= points.keys(), "extra answer")
    counts = {k: sum(len(v[k]) for v in points.values()) for k in _MODES}
    _check(packet["transport"] == dict(rows=counts["statement"], decisions=cost._digest(seen)),
           "unconfirmed transport")
    groups = sorted({(r["cohort"], r["group"]) for r in rows})
    totals = {cohort+"/"+group: _summary([r for r in rows if (r["cohort"], r["group"]) == (cohort, group)])
              for cohort, group in groups}
    splits = {s+"/"+g: _summary([r for r in rows if r["cohort"] == "fresh" and r["split"] == s
                                 and r["group"] == g]) for s in ("calibration", "holdout")
              for g in ("regular", "protection")}
    return dict(total=totals, splits=splits, positions=counts, targets=len(seen), cases=rows, differences=delta)


def score(packet):
    from . import tint_study
    cases = boards()
    old = tint_study.raw()
    for c in cases:
        if c["cohort"] != "history":
            continue
        key = c["id"]
        _check(packet["anchors"][key]["term"] == old["anchors"][key], "previous positions changed")
        before = packet["answers"].get(key, {}).get("term")
        expected = old["answers"][key][1] if key in old["answers"] else None
        _check(_json(before) == _json(expected), "previous scalar decision changed")
    return _score(cases, packet)


def _input(batch, explicit):
    rows = []
    for item in batch:
        start, end = item["start"], item["end"]
        text = item["source"].encode()[start:end].decode()
        if explicit:
            row = dict(file=item["file"], text=text, start=start, end=end, fact=FACT, contract=OPTIONS)
        else:
            row = dict(file=item["file"], text=text, range=dict(byteOffset=dict(start=start, end=end)),
                       language="sql", ruleId=_NAMES["statement"])
        rows.append(cost._compact(row))
    return b"".join(rows)


class _Batch(cost.Comparison):
    def header(self, jobs, engine):
        frames = [{k:j["rows"][0][k] for k in ("file", "source", "start", "end")} | {"id":j["id"]}
                  for j in jobs]
        header = super().header(frames, engine)
        # "rows" is the raw sample array in fact_cost. The workload digest
        # already commits to every row and its order, including batch sizes.
        return dict(header, protocol="azurite-two-cli-batches-v1", jobsSha256=cost._digest(jobs))

    def summarize(self, path, jobs, expected, engine, groups):
        for arm in ("before", "after"):
            for job in jobs:
                _check(expected[arm][job["id"]]["count"] == len(job["rows"]),
                       "different CLI batch size")
        return super().summarize(path, jobs, expected, engine, groups)

    def trial(self, jobs, arm, engine):
        cold, repeat, decisions = [], [], []
        for job in jobs:
            rows = job["rows"]
            names = [item["file"] for item in rows]
            explicit = arm == "before"
            data = _input(rows, explicit)
            with TemporaryDirectory() as temp, chdir(temp):
                for item in rows:
                    Path(item["file"]).write_bytes(item["source"].encode())
                first, elapsed = _stream(names, data, explicit)
                second, again = _stream(names, data, explicit)
            _check(_json(first) == _json(second) and len(first) == len(rows), "inconsistent CLI repeat")
            cold.append(elapsed)
            repeat.append(again)
            decisions.append([job["id"], dict(count=len(first), sha256=cost._digest(first))])
        return dict(cold=cold, repeat=repeat, answersSha256=cost._digest(decisions),
                    engineSha256=engine), decisions


TIMER = _Batch(FACT, OPTIONS, OPTIONS)


def workload(packet):
    from copy import deepcopy
    cases = boards()
    jobs, expected, groups = [], {}, {}
    for cohort in ("history", "fresh"):
        batch, decisions = [], []
        for i, c in enumerate(cases):
            if c["cohort"] != cohort or not _hit(c, "statement", packet["anchors"]):
                continue
            item = _job(c, i)
            batch.append(item)
            reply = deepcopy(packet["answers"][c["id"]]["statement"])
            decisions.append(_local_paths(reply, {c["file"]: item["file"]}))
        jobs.append(dict(id=cohort, rows=batch))
        expected[cohort] = dict(count=len(batch), sha256=cost._digest(decisions))
        groups[cohort] = [cohort]
    return jobs, dict(before=expected, after=expected), groups
