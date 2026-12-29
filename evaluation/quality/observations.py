"""New neutral syntax trials on five fixed sets of classroom exercises."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from jstring import Inspector
from evaluation.cwe.experiment import _span
from evaluation.cwe.grammars import arguments
from evaluation.cwe.syntax_checks import _MARKER, _SUFFIX, _terminated
from . import arity, guard_oracle, loop_progress, quotients, shift_counts
from .observation_rules import LANGUAGE, pack, rules, selectors

PACK = "aa013b1c59ab69534e2d415aac9172caaf2311329168b2e366ab3357503c1640"
INPUTS = {
    "shifts": "39c5bea66d542f22c851f6b42f1bc82e2ab29909cd71013248d3fc6b69896dc5",
    "quotients": "098ccbbb317a238c435e1e5ccc05e7a2d5a55b39836427f92debd98b2e4ec8f3",
    "arity": "525f6dd5587312fb226e35446ae63f3d0ab05e5863e7f04f2160b85b808d514b",
    "guards": "54b95319f670aaf33d12bd47a9a6a4bef1e264087738f61619f65988643ed2b9",
    "loops": "27fcb32df3850d995b5162a9690a7c5cbe2a1ae33599306b26025364556d559c",
}
FAMILIES = {"shifts": "binary", "quotients": "binary", "arity": "call", "guards": "branch", "loops": "loop"}


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


@dataclass(frozen=True)
class Case:
    fact: str
    file: str
    source: str
    start: int
    end: int | None
    expected: dict | str | None

    @property
    def ext(self):
        return self.file.rsplit(".", 1)[1]


def cases():
    for fact, suite in (("shifts", shift_counts), ("quotients", quotients), ("arity", arity)):
        data = list(suite.cases())
        _require(suite._digest(data) == INPUTS[fact], "changed inputs for " + fact)
        for row in data:
            yield Case(fact, *row["query"], row["expected"])
    questions = guard_oracle.corpus()
    _require(guard_oracle.fingerprint(questions) == INPUTS["guards"], "changed guard inputs")
    for q in questions:
        yield Case("guards", q.file, q.source, *q.seed, q.truth.verdict)
    _require(loop_progress.freeze()["inputsSha256"] == INPUTS["loops"], "changed loop inputs")
    for _, lang, marked, label in loop_progress._sources():
        yield Case("loops", "view." + lang, marked.replace("@", ""), marked.index("@"), None, label)


def _run(exe, language, sources):
    sentinel = _SUFFIX[language][1]
    payload = {k: (_terminated(v) + sentinel + "\n").encode() for k, v in sources.items()}
    with TemporaryDirectory() as tmp:
        config = Path(tmp)
        docs = config / "rules.yml"
        docs.write_bytes(pack(language))
        root = config / "examples"
        root.mkdir()
        for name, data in payload.items():
            _require(_MARKER not in sources[name], "reserved transport identifier")
            (root / name).write_bytes(data)
        cmd = [exe, "scan", *arguments(language, config), "--rule", str(docs.resolve()),
               "--json=stream", "--threads", "1", "--no-ignore", "global", "--no-ignore", "parent", "."]
        reply = subprocess.run(cmd, cwd=root, capture_output=True, timeout=120)
        _require(reply.returncode == 0, reply.stderr.decode(errors="replace")[:512] or "failed observation scan")
    return _positions(language, sources, payload, reply.stdout)


def _positions(language, sources, payload, stream):
    seen, results = set(), {name: set() for name in sources}
    ext = _SUFFIX[language][0]
    ids = {f"observe-{kind}-{ext}": kind for kind in (*selectors(language), "transport")}
    for line in stream.splitlines():
        record = json.loads(line)
        name = record["file"].replace("\\", "/").removeprefix("./")
        _require(name in payload and record["severity"] == "info" and record["language"] == language,
                 "unexpected file or language")
        family = ids[record["ruleId"]]
        start, end = _span(record, payload[name])
        if family == "transport":
            _require(name not in seen and record["text"] == _MARKER and start >= len(sources[name].encode()),
                     "ambiguous file marker")
            seen.add(name)
        else:
            key = family, start, end
            _require(end <= len(sources[name].encode()) and key not in results[name], "invalid candidate extent")
            results[name].add(key)
    _require(seen == sources.keys(), "a fixture did not reach the scanner")
    return {name: sorted(rows) for name, rows in results.items()}


def _project(view, file, kind, lo, hi):
    node = view.evaluator.exact_node(file, lo, hi)
    _require(node is not None and node.byte_range == (lo, hi), "different candidate trees")
    if kind == "branch":
        node = node.child_by_field_name("condition")
        _require(node is not None, "no branch condition")
        # Strip a single mandatory pair only. Grouping in the expression
        # itself remains part of the selected expression.
        if view.evaluator.language_of(file) in {"java", "javascript", "typescript"}:
            _require(node.type == "parenthesized_expression" and node.named_child_count == 1,
                     "unrecognized condition range")
            node = node.named_child(0)
    return node.byte_range


def classify(fact, value):
    if value is None or value == "unknown":
        return None
    if fact == "guards":
        return None if value == "unreachable" else value in {"always-true", "always-false"}
    if fact == "loops":
        return value == "persistent"
    if fact == "shifts":
        return value["outside"] != "none"
    if fact == "quotients":
        if not value["complete"] or value["operator"] == "%":
            return None
        return value["fractional"] != "none"
    if fact == "arity":
        return value["contract"] == "incompatible"
    raise ValueError("unknown fact")


def action(fact, item):
    if item.get("complete") is not True or item.get("reasons") != []:
        return "unknown"
    value = (item["verdict"] if fact == "guards" else item["status"] if fact == "loops" else item)
    flag = classify(fact, value)
    return "out-of-scope" if flag is None else "keep" if flag else "remove"


def _analyse(file, source, fact, positions):
    view = Inspector({file: source})
    root = view.evaluator.root_of(file)
    _require(root is not None and not root.has_error, "different source parse")
    candidates = [_project(view, file, family, a, b) for family, a, b in positions if family == FAMILIES[fact]]
    _require(len(candidates) == len(set(candidates)), "duplicate candidate")
    answers = view.at_many(file, candidates, facts=fact)
    result = {}
    for span, row in zip(candidates, answers, strict=True):
        _require(row.get("byteOffset") == dict(start=span[0], end=span[1]), "incorrect inspection point")
        item = row["facts"][fact]
        result[span] = (action(fact, item), bool(item.get("assumptions")))
    return result


def _score(case, predictions):
    selected = [span for span in predictions if span[0] == case.start and case.end in (None, span[1])]
    _require(len(selected) <= 1, "ambiguous selected site")
    value, assumed = predictions[selected[0]] if selected else ("miss", False)
    label = classify(case.fact, case.expected)
    counts = Counter(total=1, syntaxHit=int(bool(selected)), unknown=int(value == "unknown"), assumed=int(assumed))
    if label is not None:
        _require(value != "out-of-scope", "inconsistent measured contract")
        if label:
            counts.update(positive=1, syntaxMiss=int(not selected), addedMiss=int(value == "remove"),
                          positiveReview=int(value in {"keep", "unknown"}))
        else:
            counts.update(negative=1, syntaxNegativeReview=int(bool(selected)),
                          negativeReview=int(value in {"keep", "unknown"}))
        counts.update(labelledUnknown=int(value == "unknown"))
    else:
        counts.update(ungraded=1, ungradedHit=int(bool(selected)), ungradedUnknown=int(value == "unknown"))
    other = [v for site, (v, _) in predictions.items() if site not in selected]
    counts.update(otherPositions=len(other), otherReviews=sum(v != "remove" for v in other))
    return counts, (label, value, assumed)


def measure(scanner, out):
    exe = shutil.which(scanner)
    _require(exe, "ast-grep missing")
    exe = str(Path(exe).resolve())
    version = subprocess.check_output([exe, "--version"], text=True, timeout=15).strip()
    _require(version == "ast-grep 0.51.4", "unexpected scanner")
    _require(sha256(b"".join(pack(v) for k, v in sorted(LANGUAGE.items()))).hexdigest() == PACK,
             "observation pack changed")
    if out.exists() and any(out.iterdir()):
        raise ValueError("expected an empty observation output directory")
    out.mkdir(parents=True, exist_ok=True)
    groups, ids = defaultdict(dict), set()
    for key, case in enumerate(cases()):
        identity = (case.fact, case.file, case.source, case.start, case.end)
        _require(identity not in ids, "repeated observation")
        ids.add(identity)
        groups[case.ext][f"X{key:05}.{case.ext}"] = case
    totals = defaultdict(Counter)
    by_language = defaultdict(lambda: defaultdict(Counter))
    timing, records, rulesets, positions = {}, [], {}, {}
    for ext, batch in sorted(groups.items()):
        lang = LANGUAGE[ext]
        rulesets[ext] = sha256(rules(lang)).hexdigest()
        (out / (ext + ".yml")).write_bytes(rules(lang))
        t0 = perf_counter_ns()
        captures = _run(exe, lang, {k: sample.source for k, sample in batch.items()})
        t1 = perf_counter_ns()
        predictions = {k: _analyse(s.file, s.source, s.fact, captures[k]) for k, s in batch.items()}
        t2 = perf_counter_ns()
        timing[ext] = dict(syntaxNs=t1-t0, inspectNs=t2-t1)
        positions[ext] = _digest(captures)
        for name, sample in batch.items():
            counts, result = _score(sample, predictions[name])
            totals[sample.fact].update(counts)
            by_language[sample.fact][ext].update(counts)
            records.append([name, sample.fact, _digest([sample.source, sample.start, sample.end]), result,
                            captures[name], sorted((a, b, v, assumed) for (a, b), (v, assumed)
                                                   in predictions[name].items())])
    _require(groups.keys() == LANGUAGE.keys(), "missing language")
    ledger = b"".join(json.dumps(row, separators=(",", ":")).encode() + b"\n" for row in records)
    (out / "observations.jsonl").write_bytes(ledger)
    result = dict(schema=1, astGrep=version, inputs=INPUTS, rulesSha256=rulesets, packSha256=PACK,
                  positions=positions, decisionsSha256=sha256(ledger).hexdigest(), totals=totals,
                  byLanguage=dict(by_language))
    (out / "observations.json").write_bytes((json.dumps(result, sort_keys=True, indent=2) + "\n").encode())
    return result, timing


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", required=True, type=Path)
    cli.add_argument("--ast-grep", default="ast-grep")
    args = cli.parse_args()
    report, timing = measure(args.ast_grep, args.out)
    print(json.dumps(dict(scores=report["totals"], times=timing), sort_keys=True))
