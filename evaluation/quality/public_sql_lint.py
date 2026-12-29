"""Offline SQLFluff ST10 fixture audit, blind queries and independent scoring.

Only the predict command imports the candidate. It takes anonymous queries
without rule labels, case names, expected sites, or reference answers.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re
from time import perf_counter_ns


POLICY = "sqlfluff-st10-comparison-operands-v1"
REVISION = "5f6d8626c8c13537866ec476e82bb9781afb32ac"
FILES = {
    "ST10.yml": "9bde163c8161c3c8ba226a76cc115862de99c9165ab5a04f32f40fc0a2203af0",
    "LICENSE.md": "74be6306100baa19b0bada4ee1f61156223a2424cb690a5e3ea1d7301043bc64",
}
FROZEN = "581b015f81328ba7e9717e2b0e67695cf0e5f4c278780b0f40c331899ff20bdd"
BLIND = "9def4d49b0d6a3f8ef9d3ba9df76e830422d7a74783b3b14a4485e30034265e5"
FILE = "subject.sql"
FACT = "comparands"
OPS = ("=", "<>", "!=", "<", "<=", ">", ">=")


def _check(condition, message):
    if not condition:
        raise ValueError(message)


def _encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def _digest(value):
    return sha256(_encode(value)).hexdigest()


def _blocks(data):
    """Read only the pinned literal-block subset. Never interpret YAML tags."""
    lines = data.splitlines(keepends=True)
    _check(lines and lines[0] == b"rule: ST10\n" and b"\r" not in data, "wrong fixture format")
    starts = [i for i, s in enumerate(lines) if re.fullmatch(rb"[a-zA-Z_]\w*:\n", s)]
    _check(starts and len({lines[i] for i in starts}) == len(starts), "missing or duplicate example")
    _check(all(not s.strip() for s in lines[1:starts[0]]), "unexpected fixture prefix")
    roles = ["blank"] * len(lines)
    roles[0] = "rule"
    blocks = []
    for a, b in zip(starts, [*starts[1:], len(lines)]):
        roles[a] = "example"
        marker, config, payload = None, [], []
        for i in range(a + 1, b):
            line = lines[i]
            if not line.strip():
                continue
            if line.startswith(b"  #"):
                roles[i] = "comment"
            elif line in (b"  pass_str: |\n", b"  fail_str: |\n"):
                _check(marker is None and not config, "duplicate label")
                marker = i
                roles[i] = "label"
            elif line == b"  configs:\n":
                _check(payload and not config, "unexpected configuration")
                config.append(i + 1)
                roles[i] = "config"
            elif line.startswith(b"    "):
                _check(marker is not None, "body without label")
                if config:
                    config.append(i + 1)
                    roles[i] = "config"
                else:
                    payload.append(i)
                    roles[i] = "sql"
            else:
                raise ValueError("unsupported fixture field")
        _check(payload and payload[0] == marker + 1, "empty or ambiguous literal")
        start, end = payload[0], payload[-1] + 1
        _check(all(r in ("blank", "sql") for r in roles[start:end]), "nonliteral content")
        # YAML literal with clip chomping preserves internal blanks and one final LF.
        sql = b"".join(s[4:] if s.strip() else b"\n" for s in lines[start:end])
        meta = dict(fixtureLine=a + 1, sqlLines=[start + 1, end], labelLine=marker + 1,
                    label="fail" if lines[marker].startswith(b"  fail_") else "pass",
                    configLines=config, sourceSha256=sha256(sql).hexdigest())
        blocks.append((sql, meta))
    return blocks, roles


_TOKEN = re.compile(
    rb"""\s+|'(?:''|[^'])*'|"(?:""|[^"])*"|:[A-Za-z_]\w*|[A-Za-z_\x80-\xff][\w$\x80-\xff]*"""
    rb"""|[0-9]+|!=|<>|<=|>=|[=<>;,().%*+/\[\]-]"""
)
_BREAKS = set(b"SELECT WHERE AND OR ON WHEN THEN ELSE END AS FROM JOIN CASE , ;".split())


def _tokens(sql):
    pos, result = 0, []
    while pos < len(sql):
        token = _TOKEN.match(sql, pos)
        _check(token, "unsupported SQL token")
        pos = token.end()
        if not token[0].isspace():
            result.append((token[0], token.start(), pos))
    return result


def _operand(tokens, i, step):
    edges = {b"(": b")", b"[": b"]"}
    if step < 0:
        edges = {v: k for k, v in edges.items()}
    stack, indices = [], []
    j = i + step
    while 0 <= j < len(tokens):
        token = tokens[j][0]
        if token in edges:
            stack.append(edges[token])
        elif token in edges.values():
            if not stack:
                break
            _check(token == stack.pop(), "unbalanced operand")
        elif not stack and token.upper() in _BREAKS:
            break
        indices.append(j)
        j += step
    _check(indices and not stack, "incomplete operand")
    a, b = min(indices), max(indices)
    return [tokens[a][1], tokens[b][2]], [k[0] for k in tokens[a:b + 1]]


def _position(data, span):
    return dict(file=FILE, line=data.count(b"\n", 0, span[0]) + 1,
                byteOffset=dict(start=span[0], end=span[1]))


def _aligned(root, span, left, right, op):
    node = root.descendant_for_byte_range(*span)
    if not node or node.type != "binary_expression" or list(node.byte_range) != span:
        return False
    for name, expected in (("left", left), ("right", right), ("operator", op)):
        part = node.child_by_field_name(name)
        if not part or list(part.byte_range) != expected:
            return False
    return True


def _sites(data, root, configured):
    tokens = _tokens(data)
    operators = {s.encode() for s in OPS}
    for i, (token, start, end) in enumerate(tokens):
        if token not in operators:
            continue
        left, lhs = _operand(tokens, i, -1)
        right, rhs = _operand(tokens, i, 1)
        span = [left[0], right[1]]
        aligned = _aligned(root, span, left, right, [start, end])
        protect = [name for name, condition in (("unrendered-config", configured),
                    ("parse-error", root.has_error), ("no-exact-node", not aligned)) if condition]
        expected = "protect" if protect else ("same" if lhs == rhs else "different")
        yield dict(span=span, line=data.count(b"\n", 0, span[0]) + 1,
                   operator=token.decode(), operatorSpan=[start, end],
                   left=_position(data, left), right=_position(data, right),
                   protect=protect, expected=expected, aligned=aligned,
                   expressionSha256=sha256(data[slice(*span)]).hexdigest())


def prepare(data):
    """Build separate labelled and unlabelled records without importing jstring."""
    from tree_sitter import Language, Parser
    import tree_sitter_sql

    parser = Parser(Language(tree_sitter_sql.language()))
    blocks, roles = _blocks(data)
    cases, tasks = [], {}
    for sql, meta in blocks:
        root = parser.parse(sql).root_node
        sites = list(_sites(sql, root, bool(meta["configLines"])))
        for site in sites:
            task = dict(file=FILE, sql=sql.decode(), span=site["span"])
            site["id"] = _digest(task)
            tasks[site["id"]] = task
        cases.append(dict(meta, parseError=root.has_error, sites=sites,
                          unavailable=None if sites else "no binary comparison"))
    queries = [dict(id=k, **tasks[k]) for k in sorted(tasks)]
    sites = [s for c in cases for s in c["sites"]]
    counts = dict(lines=Counter(roles), examples=Counter(c["label"] for c in cases),
                  distinctSources=len({c["sourceSha256"] for c in cases}),
                  distinctExpressions=len({s["expressionSha256"] for s in sites}),
                  noTarget=sum(not c["sites"] for c in cases),
                  sites=Counter(s["expected"] for s in sites), queries=len(queries),
                  protections=Counter(reason for s in sites for reason in s["protect"]))
    manifest = dict(policy=POLICY, revision=REVISION, files=FILES, operators=list(OPS),
                    querySha256=_digest(queries), counts=counts, lineRoles=roles, cases=cases)
    return manifest, queries


def load_fixture(directory):
    data = {}
    for name, digest in FILES.items():
        raw = (directory / name).read_bytes()
        _check(sha256(raw).hexdigest() == digest, f"unexpected {name}")
        data[name] = raw
    manifest, queries = prepare(data["ST10.yml"])
    _check(_digest(manifest) == FROZEN and _digest(queries) == BLIND, "inventory drift")
    return manifest, queries


def predict(queries, inspector, *, reverse=False):
    records = []
    start = perf_counter_ns()
    for task in reversed(queries) if reverse else queries:
        record = dict(id=task["id"])
        try:
            view = inspector({task["file"]: task["sql"].encode()})
            for k in ("first", "repeat"):
                answer = view.at(task["file"], *task["span"], facts=FACT)
                record[k] = deepcopy(answer)
        except Exception as exc:
            record["exception"] = type(exc).__name__
        records.append(record)
    elapsed = (perf_counter_ns() - start) / 1e6
    records.sort(key=lambda r: r["id"])
    return dict(policy=POLICY, querySha256=_digest(queries), rowsSha256=_digest(records),
                reverse=reverse, totalMs=round(elapsed, 3), rows=records)


def _candidate(queries, expected, reverse):
    _check(_digest(queries) == BLIND, "unexpected blind queries")
    from .public_python_bindings import engine_digest
    import jstring

    root = Path(jstring.__file__).parent
    _check(engine_digest(root) == expected, "engine mismatch")
    report = predict(queries, jstring.Inspector, reverse=reverse)
    _check(engine_digest(root) == expected, "engine changed")
    return dict(report, engineSha256=expected)


def _at(actual, expected):
    return (isinstance(actual, dict) and actual.get("file") == expected["file"]
            and type(actual.get("line")) is int and actual["line"] == expected["line"]
            and _encode(actual.get("byteOffset")) == _encode(expected["byteOffset"]))


def classify(site, record):
    """Check response coordinates without consulting either reference label."""
    if "exception" in record:
        return "error", record["exception"]
    if "first" not in record or "repeat" not in record:
        return "missing", "incomplete pair"
    answer = record["first"]
    if _digest(answer) != _digest(record["repeat"]):
        return "unstable", "repeat differs"
    a, b = site["span"]
    selected = dict(file=FILE, line=site["line"], byteOffset=dict(start=a, end=b))
    if not _at(answer, selected) or answer.get("language") != "sql":
        return "misaligned", "selection"
    facts = answer.get("facts")
    if not isinstance(facts, dict) or not isinstance(facts.get(FACT), dict):
        return "missing", "absent fact"
    fact = facts[FACT]
    if not _at({**selected, **fact}, selected):
        return "misaligned", "comparison"
    complete, reasons, status = (fact.get(k) for k in ("complete", "reasons", "status"))
    assumptions = fact.get("assumptions", [])
    if not isinstance(reasons, list) or not isinstance(assumptions, list):
        return "invalid", "reason or assumption format"
    if complete is False and status is None and reasons:
        return "unavailable", "no operand fact"
    if fact.get("kind") != "comparison-operands":
        return "invalid", "wrong kind"
    if complete is False and status == "unknown" and reasons:
        if fact.get("left") is not None or fact.get("right") is not None:
            return "invalid", "partial operand evidence"
        return "unknown", str(reasons[0])
    if complete is not True or reasons or status not in ("same", "different"):
        return "invalid", "inconsistent completeness"
    if fact.get("operator") != site["operator"]:
        return "misaligned", "operator"
    for side in ("left", "right"):
        if not _at(fact.get(side), site[side]):
            return "misaligned", side
    return ("conditional-" if assumptions else "") + status, None


def _grade(expected, status):
    if expected == "protect":
        if status == "unknown":
            return "abstained"
        if status in ("same", "different"):
            return "overclaimed"
    elif status in ("same", "different"):
        return "matched" if expected == status else "contradiction"
    return status


def _case_status(observations):
    if not observations:
        return "no-target"
    if "same" in observations:
        return "fail"
    if all(v == "different" for v in observations):
        return "pass"
    return "unresolved"


def score(manifest, answers):
    _check(answers.get("policy") == POLICY and answers.get("querySha256") == manifest["querySha256"],
           "different inputs or policy")
    _check(_digest(answers["rows"]) == answers.get("rowsSha256"), "response digest mismatch")
    index = defaultdict(list)
    for record in answers["rows"]:
        index[record["id"]].append(record)
    cases, rows, requested = [], [], set()
    for case in manifest["cases"]:
        observed = []
        for site in case["sites"]:
            key = site["id"]
            requested.add(key)
            records = index.get(key, ())
            if not records:
                status, reason = "missing", "no prediction"
            elif len(records) > 1:
                status, reason = "duplicate", "multiple predictions"
            else:
                status, reason = classify(site, records[0])
            expected = site["expected"]
            observed.append("protected-input" if expected == "protect" else status)
            rows.append(dict(id=key, example=case["fixtureLine"], line=site["line"], span=site["span"],
                             operator=site["operator"], expected=expected, protect=site["protect"],
                             status=status, reason=reason, grade=_grade(expected, status)))
        decision = _case_status(observed)
        label = case["label"]
        grade = (decision if decision in ("no-target", "unresolved")
                 else "agrees" if label == decision else "disagrees")
        cases.append(dict(example=case["fixtureLine"], label=label, decision=decision, grade=grade,
                          sites=len(observed), incomplete=sum(s not in ("same", "different") for s in observed)))
    extra = [record["id"] for record in answers["rows"] if record["id"] not in requested]
    per_label = {k: Counter(c["decision"] for c in cases if c["label"] == k) for k in ("fail", "pass")}
    per_site = {k: Counter(s["grade"] for s in rows if s["expected"] == k)
                for k in ("same", "different", "protect")}
    summary = dict(labels=per_label, sites=per_site, observations=Counter(s["status"] for s in rows),
                   extra=len(extra), counted=len(cases), positions=len(rows))
    return dict(policy=POLICY, manifestSha256=_digest(manifest), engineSha256=answers.get("engineSha256"),
                answerSha256=answers["rowsSha256"], summary=summary, cases=cases, sites=rows,
                extras=extra, gradesSha256=_digest([cases, rows, extra]))


def transitions(previous, current):
    _check(previous.get("policy") == current["policy"]
           and previous.get("manifestSha256") == current["manifestSha256"], "incompatible baseline")
    for result in (previous, current):
        _check(result["gradesSha256"] == _digest([result["cases"], result["sites"], result["extras"]]),
               "grade digest mismatch")
    changes = {}
    for category in ("cases", "sites"):
        before, after = previous[category], current[category]
        _check(len(before) == len(after), "changed denominator")
        matrix, losses = Counter(), []
        for old, new in zip(before, after):
            identity = ("example", "label") if category == "cases" else ("example", "id", "expected")
            _check(all(old[k] == new[k] for k in identity), "changed reference position")
            matrix[old["grade"] + " -> " + new["grade"]] += 1
            if old["grade"] in ("agrees", "matched", "abstained") and old["grade"] != new["grade"]:
                losses.append({k: old[k] for k in identity})
        changes[category] = dict(transitions=matrix, regressions=losses)
    return dict(previousEngine=previous.get("engineSha256"), **changes)


def _save(path, data):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, sort_keys=True, indent=2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    freeze, run, grade = (commands.add_parser(k) for k in ("freeze", "predict", "score"))
    for cmd in (freeze, run, grade):
        cmd.add_argument("--out", type=Path, required=True)
    for cmd in (freeze, grade):
        cmd.add_argument("--fixture", type=Path, required=True)
    for cmd in (freeze, run):
        cmd.add_argument("--queries", type=Path, required=True)
    run.add_argument("--engine-sha256", required=True)
    run.add_argument("--reverse", action="store_true")
    grade.add_argument("--answers", type=Path, required=True)
    grade.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    if args.command == "predict":
        anonymous = json.loads(args.queries.read_bytes())
        report = _candidate(anonymous, args.engine_sha256, args.reverse)
        print(report["rowsSha256"], report["totalMs"])
    else:
        manifest, queries = load_fixture(args.fixture)
        if args.command == "freeze":
            _save(args.queries, queries)
            report = manifest
            print(FROZEN, BLIND)
        else:
            report = score(manifest, json.loads(args.answers.read_bytes()))
            if args.baseline:
                report["comparison"] = transitions(json.loads(args.baseline.read_bytes()), report)
            print(report["gradesSha256"])
    _save(args.out, report)


if __name__ == "__main__":
    main()
