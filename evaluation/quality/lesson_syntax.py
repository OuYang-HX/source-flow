"""Offline SARD 111 classroom baseline. Only capture(binary, archive) runs tools."""
from collections import Counter
from hashlib import file_digest, sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from evaluation.cwe import suite, syntax_checks

_ARCHIVE = "d985f4177c2bcd7b03455a05c1c8f2e755f55c9eb250accd052f05f877347e60"
_REGISTRATION = "4bf00a22a2778f059ce76263b7d76561c1805fbad5b7d4a24705188f71c13585"
_RULES = "dfbb21ea839d928117438ec3cbf73ddf64b37744cac2589d10eb3cf93224213e"
_DIRECT = {193, 252, 390, 395, 396, 397, 478, 481, 483, 484, 486, 570, 571, 584, 597}
_ABSENT = {253, 482, 681}
_ELIGIBLE = _DIRECT | _ABSENT
_MARKER = syntax_checks._MARKER
_TRANSPORT = ("id: edu-transport\nlanguage: Java\nseverity: info\n"
              f"message: Fixture marker.\nrule:\n  kind: identifier\n  regex: '^{_MARKER}$'")


def _check(ok, reason):
    if not ok:
        raise ValueError(reason)


def _pack():
    pairs, packs = syntax_checks.load_pairs()
    docs = packs["Java"]
    raw = "\n---\n".join(docs).encode()
    _check(sha256(raw).hexdigest() == _RULES, "changed Java pack")
    codes = {p.id: p.cwe for p in pairs.values() if p.language == "Java"}
    rules = []
    for tag, doc in zip(codes, docs, strict=True):
        _check(f"id: {tag}" in doc.splitlines(), "Java pack order mismatch")
        rules.append(dict(id=tag, cwe=codes[tag], sha256=sha256(doc.encode()).hexdigest()))
    _check(Counter(c for c in codes.values() if c in _ELIGIBLE) == Counter(_DIRECT),
           "unexpected direct coverage")
    return raw + b"\n---\n" + _TRANSPORT.encode() + b"\n", codes, rules


def _inputs(archive):
    from . import syntax_lessons

    with archive.open("rb") as stream:
        _check(file_digest(stream, "sha256").hexdigest() == _ARCHIVE, "wrong classroom archive")
        syntax_lessons.verify(archive)
        raw = syntax_lessons.RESULT.read_bytes()
        _check(sha256(raw).hexdigest() == _REGISTRATION, "changed registration")
        groups = [g for g in json.loads(raw)["groups"] if g["eligible"]]
        _check(Counter(g["cwe"] for g in groups) == Counter(_ELIGIBLE), "unexpected groups")
        expected = {c["number"]: (g["cwe"], c) for g in groups for c in g["cases"]}
        _check(len(expected) == sum(len(g["cases"]) for g in groups), "duplicate case")
        stream.seek(0)
        result = {}
        with ZipFile(stream) as data:
            for case in suite._index(data)[0]:
                if case.cwe not in _ELIGIBLE:
                    continue
                code, row = expected.pop(case.number)
                member, = case.files
                meta, = row["files"]
                _check(code == case.cwe and meta["lines"] == list(member.lines), "case mismatch")
                name = f"U{case.number}.java"
                result[name] = (case.number, code, meta["methods"], data.read(member.path))
        _check(not expected, "missing case")
        return result


def _marked(source):
    end = b"\r\n" if source.endswith(b"\r\n") else b"\n"
    return (source if source.endswith(b"\n") else source + end) + syntax_checks._SUFFIX["Java"][1].encode() + end


def _collect(batch, codes, syntax, boundaries):
    markers = set()
    cross = Counter()
    records = {}
    for name, (number, code, methods, source) in batch.items():
        records[name] = dict(number=number, cwe=code, sha256=sha256(source).hexdigest(),
                             declarations=[], hits=None if code in _ABSENT else [])
    for primary, rows in ((True, syntax), (False, boundaries)):
        for hit in rows:
            name = hit["file"].replace("\\", "/").removeprefix("./")
            _check(name in batch and hit["language"] == "Java", "unexpected file or language")
            record = records[name]
            _, code, methods, source = batch[name]
            tag = hit["ruleId"]
            if primary:
                _check(hit["severity"] == "info", "unexpected syntax severity")
                if tag == "edu-transport":
                    marked = _marked(source)
                    lo, hi = syntax_checks._span(hit, marked)
                    _check(name not in markers and hit["text"] == _MARKER
                           and lo == marked.index(_MARKER.encode(), len(source)), "bad marker")
                    markers.add(name)
                    continue
            lo, hi = syntax_checks._span(hit, source)
            if not primary:
                _check(tag in {"classroom-java-declaration", "classroom-java-assertion"},
                       "unknown boundary rule")
                if tag == "classroom-java-declaration":
                    record["declarations"].append([lo, hi])
                continue
            _check(tag in codes, "unknown syntax rule")
            if codes[tag] != code:
                cross[tag] += 1
                continue
            owners = [i for i, m in enumerate(methods) if m["start_byte"] <= lo < hi <= m["end_byte"]]
            _check(len(owners) <= 1, "ambiguous ownership")
            record["hits"].append(dict(rule_id=tag, start_byte=lo, end_byte=hi,
                                       method_index=owners[0] if owners else None))
    _check(markers == batch.keys(), "missing marker")
    for name, record in records.items():
        record["declarations"].sort()
        _check(record["declarations"] == [[m["start_byte"], m["end_byte"]] for m in batch[name][2]],
               "method boundaries differ")
        if record["hits"] is not None:
            record["hits"].sort(key=lambda h: (h["start_byte"], h["end_byte"], h["rule_id"]))
    return list(records.values()), cross, len(markers)


def capture(binary: Path, archive: Path):
    """Return position records with zero-based method indices and half-open byte spans."""
    if not isinstance(binary, Path) or not isinstance(archive, Path):
        raise TypeError("two paths required")
    pack, codes, rules = _pack()
    inputs = _inputs(archive)
    boundary = Path(__file__).resolve().parent / "assertions/java.yml"
    exe = str(binary.resolve(strict=True))
    version = subprocess.run([exe, "--version"], capture_output=True, check=True, timeout=15).stdout
    _check(version.strip() == b"ast-grep 0.51.4", "unexpected ast-grep version")
    cases, cross, markers = [], Counter(), 0
    with TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        (root / "sgconfig.yml").write_bytes(b"ruleDirs: []\n")
        (root / "syntax.yml").write_bytes(pack)
        declarations = boundary.read_bytes()
        _check(sha256(declarations).hexdigest() ==
               "bba687979e92638ac52d9a76cd49c5e276761684900d5884a7c428de977a35ba",
               "changed declaration rules")
        (root / "bounds.yml").write_bytes(declarations)
        names = list(inputs)
        for offset in range(0, len(names), 48):
            batch = {name: inputs[name] for name in names[offset:offset + 48]}
            streams = []
            for index, rule in enumerate(("syntax.yml", "bounds.yml", "syntax.yml")):
                for name, (_, _, _, source) in batch.items():
                    (root / name).write_bytes(_marked(source) if not index else source)
                cmd = [exe, "scan", "--config", "sgconfig.yml", "--rule", rule,
                       "--json=stream", "--threads", "1", "--no-ignore", "global",
                       "--no-ignore", "parent", *batch]
                run = subprocess.run(cmd, cwd=root, capture_output=True, check=True, timeout=90)
                _check(not run.stderr.strip(), "unexpected scan diagnostics")
                streams.append([json.loads(line) for line in run.stdout.splitlines()])
            marked, bounds, plain = streams
            def selected(hits):
                return Counter((h["file"], h["ruleId"], *syntax_checks._span(
                    h, batch[h["file"].replace("\\", "/").removeprefix("./")][3])) for h in hits)
            _check(selected(h for h in marked if h["ruleId"] != "edu-transport") == selected(plain),
                   "transport marker changed hits")
            rows, other, count = _collect(batch, codes, marked, bounds)
            cases.extend(rows)
            cross.update(other)
            markers += count
    _check(len(inputs) == markers == len(cases), "incomplete file coverage")
    return dict(archive_sha256=_ARCHIVE, registration_sha256=_REGISTRATION, rules_sha256=_RULES,
                declarations_sha256=sha256(declarations).hexdigest(), rules=rules,
                no_direct_rule=sorted(_ABSENT), file_count=len(inputs), marker_count=markers,
                cross_cwe_hits=dict(sorted(cross.items())), cases=sorted(cases, key=lambda r: r["number"]))
