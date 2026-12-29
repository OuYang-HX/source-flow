"""Independent source-only copy declaration checks on a pinned LLVM test family.

No downloads, execution of fixtures, lint invocations or builds. The local
input directory stays private. The generated inventory contains no C++ text.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from time import perf_counter_ns


COMMIT = "87f0227cb60147a26a1eeb4fb06e3b505e9c7261"
SUITE = "clang-tools-extra/test/clang-tidy/checkers/cppcoreguidelines/"
PREFIX = "special-member-functions"
FILES = {
    PREFIX + "-allow-missing-move-when-copy-is-deleted.cpp": (
        "deleted-copy-option", "37e21989268bd4c595d92720000178a89bb16aa0f6e23c6b463ccdda8e825814"),
    PREFIX + "-cxx-03.cpp": (
        "cxx98", "f1fad264c0161f65839519f2f4f30e6d0cbc3fb7a64c97550e50944987182cda"),
    PREFIX + "-relaxed.cpp": (
        "relaxed", "c309c224fb8cea29b2f0ce296c5def087f5ad603a04b6e59b4a8ccae429d0881"),
    PREFIX + ".cpp": (
        "default", "479ffd1c07ce333a06df16f80f6a5841493c1eea8f3b661d8b5036a95da4dd12"),
}
LICENSE = "ebcd9bbf783a73d05c53ba4d586b8d5813dcdf3bbec50265860ccc885e606f47"
INPUTS = "bb854ed441ee38f22e342e68feac215d3ca9c66189ba3a4841b3d858219a63c2"
LABELS = "9684eccccf35fd13f36d37d12db1ab8039aae1762e5f9bcca5a63df873b4b861"
INVENTORY = "3373861cf14b2ab1c580a91da8cff93848455d2fb57359ed362258560944199a"
ENGINES = {
    "direct": "fd9cf3afdcc99becb0e4ab5870016ab4d40ddd2fa5c9c41e491ef7dc4b3115fa",
    "public": "a103c18d9673391cae309d6b066fd08597b89022b2ec0372a4bb623f572b8d34",
}
AXES = ("copyConstructor", "copyAssignment")
_MEMBERS = {"copy constructor": AXES[0], "copy assignment operator": AXES[1],
            "move constructor": "moveCtor", "move assignment operator": "moveAssign",
            "destructor": "destructor", "default destructor": "destructor",
            "non-default destructor": "destructor"}
_DIAG = re.compile(
    r"// CHECK-MESSAGES:\s+\[\[@LINE([+-][0-9]+)\]\]:([0-9]+):\s+warning: "
    r"class '(\w+)' defines (.*?) but does not define (.*?) "
    r"\[cppcoreguidelines-special-member-functions\]")
_CLASS = re.compile(
    r"(?m)^(?P<template>template\s*<typename\s+\w+>\s*)?"
    r"(?P<record>(?:class|struct)\s+(?P<name>\w+)\s*(?P<base>:\s*\w+\s*)?"
    r"\{(?P<body>[^{}]*)\})\s*;")


def encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def digest(obj):
    return sha256(encode(obj)).hexdigest()


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _read(raw, file, expected):
    path = raw / file
    _require(path.stat().st_size <= 131072, "unexpected source size")
    data = path.read_bytes()
    _require(sha256(data).hexdigest() == expected, "pinned file mismatch: " + file)
    return data


def sources(raw):
    _read(raw, "LICENSE.TXT", LICENSE)
    _require({p.name for p in raw.glob(PREFIX + "*.cpp")} == set(FILES), "fixture inventory changed")
    return {file: _read(raw, file, h).decode("ascii") for file, (_, h) in FILES.items()}


def _clean(text):
    return re.sub(r"//[^\n]*", lambda m: " " * len(m[0]), text)


def _blind(text):
    # Erase comments and every spelling of a declared class consistently.
    # Equal lengths retain all byte offsets, including out-of-class mentions.
    code = _clean(text)
    mapping = {}
    for m in _CLASS.finditer(code):
        name = m["name"]
        token = "K" + str(len(mapping)).zfill(len(name) - 1)
        _require(len(name) == len(token) and token not in code and name not in mapping, "name collision")
        mapping[name] = token
    return re.sub(r"\b\w+\b", lambda m: mapping.get(m[0], m[0]), code)


def _site(file, text, start, end):
    # Every byte of the four pinned inputs is ASCII. Reject encoding drift.
    return dict(file=file, line=text.count("\n", 0, start) + 1, byteOffset=dict(start=start, end=end))


def _diagnostics(text):
    out = {}
    for line, raw in enumerate(text.splitlines(), 1):
        if "CHECK-" not in raw:
            continue
        match = _DIAG.fullmatch(raw)
        _require(match, "unmapped upstream directive")
        pos = line + int(match[1]), int(match[2])
        _require(pos not in out, "duplicate diagnostic anchor")
        values = {}
        for clause, present in ((match[4], True), (match[5], False)):
            for word in re.split(", | and | or ", clause):
                key = _MEMBERS.get(word.removeprefix("a "))
                _require(key and key not in values, "unmapped or contradictory diagnostic")
                values[key] = present
        out[pos] = (match[3], line, values)
    return out


def _declarations(file, code, block):
    # Secondary source audit. Exhaust this corpus's restricted declaration
    # grammar separately from the diagnostic labels. No engine import.
    name, body = block["name"], block["body"]
    shapes = {"X()": "ctor", "~X()": "destructor", "X(constX&)": AXES[0],
              "X&operator=(constX&)": AXES[1], "X(X&&)": "moveCtor", "X&operator=(X&&)": "moveAssign"}
    members = {}
    start = 0
    for decl in re.finditer(r"\S[^;{}]*;", body):
        _require(not body[start:decl.start()].strip(), "unmapped member syntax")
        start = decl.end()
        signature = re.sub(r"\b" + re.escape(name) + r"\b", "X", decl[0][:-1])
        compact = re.sub(r"\s+", "", signature)
        form = "declared"
        for tail, kind in (("=default", "defaulted"), ("=delete", "deleted")):
            if compact.endswith(tail):
                form = kind
                compact = compact[:-len(tail)]
        key = shapes.get(compact)
        _require(key and key not in members, "unmapped or duplicate special member")
        site = _site(file, code, block.start("body") + decl.start(), block.start("body") + decl.end())
        members[key] = dict(form=form, site=site)
    _require(not body[start:].strip(), "incomplete member declaration")
    return members


def _scan(file, text, mode):
    _require(text.isascii() and "\r" not in text and text.count("// RUN:") == 1, "source shape drift")
    _require(("-std=c++98" in text.splitlines()[0]) == (mode == "cxx98"), "mode mismatch")
    code, diagnostics = _clean(text), _diagnostics(text)
    remaining = list(code)
    rows, sites = [], []
    for block in _CLASS.finditer(code):
        selected = _site(file, code, *block.span("name"))
        column = block.start("name") - code.rfind("\n", 0, block.start("name"))
        item = diagnostics.pop((selected["line"], column), None)
        if item is not None:
            _require(block["name"] == item[0], "diagnostic and source disagree on class name")
        message, upstream = (item[1], item[2]) if item else (None, {})
        members = _declarations(file, code, block)
        shape = "template" if block["template"] else "derived" if block["base"] else "ordinary"
        cluster = digest([shape, sorted((k, v["form"]) for k, v in members.items())])
        record = _site(file, code, *block.span("record"))
        rows.append((selected, dict(mode=mode, shape=shape, cluster=cluster, site=selected,
                                    record=record, message=message, upstream=upstream, members=members)))
        sites.append(dict(line=selected["line"], column=column, message=message, shape=shape,
                          cluster=cluster, copyLabels=sum(k in upstream for k in AXES)))
        for i in range(*block.span()):
            if remaining[i] != "\n":
                remaining[i] = " "
    _require(not diagnostics, "orphan upstream message")
    nonclass = []
    for i, line in enumerate("".join(remaining).splitlines(), 1):
        if not line.strip():
            continue
        if re.fullmatch(r"(\w+)::~\1\(\)\s*(?:\{\}|= default;)", line):
            reason = "out-of-class destructor"
        elif re.fullmatch(r"\w+<(?:int|double)>\s+\w+;", line):
            reason = "object declaration"
        else:
            raise ValueError("unmapped top-level construct")
        nonclass.append(dict(line=i, reason=reason))
    return rows, dict(file=file, mode=mode, lines=len(text.splitlines()), bytes=len(text), classes=sites,
                      nonclass=nonclass, sha256=sha256(text.encode()).hexdigest(),
                      masked=sha256(_blind(text).encode()).hexdigest())


def freeze(raw):
    inputs, labels, inventory = [], [], []
    for file, text in sources(raw).items():
        pairs, summary = _scan(file, text, FILES[file][0])
        inventory.append(summary)
        for q, y in pairs:
            inputs.append(dict(id=len(inputs) + 1, **q))
            labels.append(dict(id=len(labels) + 1, **y))
    return inputs, labels, inventory


def summary(inputs, labels, inventory):
    return dict(inputs=digest(inputs), labels=digest(labels), inventory=digest(inventory),
                total=len(labels), nonclass=sum(len(f["nonclass"]) for f in inventory),
                modes=Counter(y["mode"] for y in labels), shapes=Counter(y["shape"] for y in labels),
                clusters=len({y["cluster"] for y in labels}), warnings=sum(bool(y["message"]) for y in labels),
                labelsByMode=Counter(y["mode"] for y in labels for k in AXES if k in y["upstream"]),
                conflicts=sum(y["upstream"][k] != (k in y["members"])
                              for y in labels for k in AXES if k in y["upstream"]))


def _engine():
    root = Path(__file__).resolve().parents[2] / "jstring"
    h = sha256()
    for p in sorted(root.rglob("*.py")):
        h.update(encode([p.relative_to(root).as_posix(), sha256(p.read_text(encoding="utf-8").encode()).hexdigest()]))
    return h.hexdigest()


def _ask(query, source, api):
    from jstring import Inspector

    file, span = query["file"], query["byteOffset"]
    inspector = Inspector({file: source})
    ev = inspector.evaluator
    start, end = span["start"], span["end"]
    if api == "direct":
        from jstring.copy_members import describe
        from jstring.dataflow import DataFlow
        from jstring.structure import enclosing
        from jstring.typed_calls import TypedCalls

        node = ev.exact_node(file, start, end)
        if node is None:
            return dict(missing="no-root" if ev.root_of(file) is None else "no-exact-node")
        flow = DataFlow(ev, TypedCalls(ev, unit_for=inspector._unit), inspector._unit)
        unit = inspector._unit(enclosing(node), "cpp")

        def read():
            return describe(flow, file, node, unit)
    else:
        def read():
            return inspector.at(file, start, end, facts="copy_members")["facts"]["copy_members"]

    begin = perf_counter_ns()
    answer = read()
    elapsed = perf_counter_ns() - begin
    record = dict(first=json.loads(encode(answer)), elapsed=elapsed)
    try:
        record["repeat"] = json.loads(encode(read()))
    except Exception as exc:
        record["repeatError"] = type(exc).__name__
    return record


def predict(raw, inputs, api, engine):
    _require(digest(inputs) == INPUTS and api in ENGINES, "query inventory mismatch")
    _require(engine == _engine(), "engine mismatch")
    text = sources(raw)
    masked = {file: _blind(s) for file, s in text.items()}
    results, timing = {}, {}
    for variant, files in (("original", text), ("masked", masked)):
        rows, times = [], []
        begin = perf_counter_ns()
        for query in inputs:
            try:
                row = _ask(query, files[query["file"]], api)
            except Exception as exc:
                row = dict(error=type(exc).__name__)
            if "elapsed" in row:
                times.append(row.pop("elapsed"))
            rows.append(dict(id=query["id"], **row))
        timing[variant] = dict(wallNs=perf_counter_ns() - begin, firstNs=sum(times), calls=len(times))
        results[variant] = rows
    return dict(engine=engine, api=api, inputs=INPUTS, **results), timing


def _observe(label, row):
    if "first" not in row:
        return row.get("missing", "exception"), {}
    first = row["first"]
    if encode(first) != encode(row.get("repeat")):
        return "unstable", {}
    _require(first["kind"] == "copy-members" and type(first["complete"]) is bool, "shape")
    _require(all(first[k] == label["site"][k] for k in ("line", "byteOffset")), "selection")
    _require(isinstance(first["reasons"], list) and bool(first["reasons"]) != first["complete"], "reasons")
    if not first["complete"] and first.get("record") is None:
        return "unknown", {}
    _require(first["record"] == label["record"] and "C++23 declaration rules" in first["assumptions"], "record")
    forms = {}
    for key in AXES:
        entry = first[key]
        form, site = entry["form"], entry["site"]
        _require(form in {"implicit", "defaulted", "deleted", "declared", "handwritten"}, "form")
        if form == "implicit":
            _require(site is None, "implicit site")
        else:
            start, end = site["byteOffset"]["start"], site["byteOffset"]["end"]
            bounds = label["record"]["byteOffset"]
            _require(site["file"] == label["site"]["file"] and type(site["line"]) is int
                     and bounds["start"] < start < end < bounds["end"], "member site")
        forms[key] = dict(form=form, site=site)
    _require(first["complete"] == all(item["form"] != "declared" for item in forms.values()), "completeness")
    return ("complete" if first["complete"] else "partial"), forms


def _bin(expected, observed):
    if observed is None:
        return "unresolvedPositive" if expected else "unresolvedNegative"
    if expected:
        return "TP" if observed else "FN"
    return "FP" if observed else "TN"


def _tally(items):
    counts = Counter(_bin(y, pred) for y, pred in items)
    return dict(total=len(items), **{k: counts[k] for k in
                                    ("TP", "TN", "FP", "FN", "unresolvedPositive", "unresolvedNegative")})


def _scores(items):
    # One vote per structure, copy operation and expected bit. If two
    # configurations disagree, count the whole cluster as unresolved.
    groups = {}
    for cluster, key, label, pred, complete in items:
        groups.setdefault((cluster, key, label), set()).add(pred)
    collapsed = [(label, next(iter(values)) if len(values) == 1 else None)
                 for (_, _, label), values in groups.items()]
    return dict(declaration=_tally([(y, p) for _, _, y, p, _ in items]),
                completeOnly=_tally([(y, p if known else None) for _, _, y, p, known in items]),
                distinct=_tally(collapsed))


def _audit(labels, rows):
    _require([y["id"] for y in labels] == [r["id"] for r in rows], "response order mismatch")
    stats, auxiliary, pairs = Counter(), Counter(), Counter()
    by_group = {m: [] for m in ("modern", "cxx98", "default", "relaxed", "deleted-copy-option")}
    issues = []
    for y, row in zip(labels, rows):
        try:
            status, forms = _observe(y, row)
        except (TypeError, KeyError, ValueError, IndexError):
            status, forms = "malformed", {}
        stats[status] += 1
        subset = "silent" if y["message"] is None else (
            "warning" if any(k in y["upstream"] for k in AXES) else "no-copy-label")
        problems, axis_results = [], []
        for key in AXES:
            expected = y["members"].get(key, dict(form="implicit", site=None))
            evidence = forms.get(key)
            exact = evidence == expected
            quality = "exact" if exact else "unresolved" if evidence is None else "wrong"
            auxiliary[subset + "/" + quality] += 1
            if not exact:
                problems.append(key + "/" + quality)
            if key not in y["upstream"]:
                continue
            prediction = None if evidence is None else evidence["form"] != "implicit"
            target = y["upstream"][key]
            axis_results.append(_bin(target, prediction))
            item = (y["cluster"], key, target, prediction, status == "complete")
            by_group[y["mode"]].append(item)
            if y["mode"] != "cxx98":
                by_group["modern"].append(item)
            if target != prediction:
                problems.append(key + "/" + _bin(target, prediction))
        if axis_results:
            group = "cxx98" if y["mode"] == "cxx98" else "modern"
            outcome = ("correct" if all(r in {"TP", "TN"} for r in axis_results) else
                       "wrong" if set(axis_results) & {"FP", "FN"} else "unresolved")
            pairs[group + "/" + outcome] += 1
        if problems or status != "complete":
            issues.append(dict(id=y["id"], status=status, issues=problems))
    return dict(records=stats, upstream={key: _scores(items) for key, items in by_group.items()},
                labeledClasses=pairs, sourceAudit=auxiliary, review=issues)


def score(labels, answers):
    _require(digest(labels) == LABELS and answers["inputs"] == INPUTS, "registration mismatch")
    runs = {variant: _audit(labels, answers[variant]) for variant in ("original", "masked")}
    changed = [a["id"] for a, b in zip(answers["original"], answers["masked"]) if encode(a) != encode(b)]
    return dict(**runs, maskChanges=changed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    stages = parser.add_subparsers(required=True, dest="stage")
    for stage, files in (("freeze", ("raw", "inputs", "labels", "inventory")),
                         ("predict", ("raw", "inputs", "responses")),
                         ("score", ("labels", "responses", "out"))):
        command = stages.add_parser(stage)
        for name in files:
            command.add_argument("--" + name, type=Path, required=True)
        if stage == "predict":
            command.add_argument("--api", choices=sorted(ENGINES), required=True)
            command.add_argument("--engine", help="explicit SHA-256 for an additional engine replay")
    args = parser.parse_args()

    def save(path, obj):
        with path.open("xb") as output:
            output.write(encode(obj))

    if args.stage == "freeze":
        inputs, labels, inventory = freeze(args.raw)
        _require((digest(inputs), digest(labels), digest(inventory)) == (INPUTS, LABELS, INVENTORY),
                 "fixture or extraction drift")
        save(args.inputs, inputs)
        save(args.labels, labels)
        save(args.inventory, inventory)
        report = summary(inputs, labels, inventory)
    elif args.stage == "predict":
        answers, timing = predict(args.raw, json.loads(args.inputs.read_bytes()), args.api,
                                  args.engine or ENGINES[args.api])
        save(args.responses, answers)
        report = dict(engine=answers["engine"], responses=digest(answers), timing=timing)
    else:
        result = score(json.loads(args.labels.read_bytes()), json.loads(args.responses.read_bytes()))
        save(args.out, result)
        report = dict(records=result["original"]["records"], modern=result["original"]["upstream"]["modern"],
                      legacy=result["original"]["upstream"]["cxx98"], changes=result["maskChanges"])
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
