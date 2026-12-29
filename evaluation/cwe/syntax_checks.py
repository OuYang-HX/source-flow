"""Paired syntax checks for small classroom examples. Never read a target repository."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from textwrap import dedent

from jstring import Inspector

from .experiment import _span
from .grammars import arguments

FIXTURES = Path(__file__).with_name("syntax")
# The marker is separate from the example. A missing negative file is not a pass.
_MARKER = "sfSyntaxTransport"
_SUFFIX = {
    "Java": ("java", "class sfSyntaxTransport {}"),
    "Python": ("py", "sfSyntaxTransport = 0"),
    "JavaScript": ("js", "const sfSyntaxTransport = 0;"),
    "TypeScript": ("ts", "const sfSyntaxTransport = 0;"),
    "Tsx": ("tsx", "const sfSyntaxTransport = 0;"),
    "arkts": ("ets", "const sfSyntaxTransport: number = 0;"),
    "sql": ("sql", "SELECT sfSyntaxTransport;"),
    "C": ("c", "int sfSyntaxTransport;"),
    "Cpp": ("cpp", "int sfSyntaxTransport;"),
    "Rust": ("rs", "fn sfSyntaxTransport() {}"),
    "Go": ("go", "var sfSyntaxTransport int"),
}
_SHORT = {**{key: key.lower() for key in _SUFFIX}, "JavaScript": "js", "TypeScript": "ts", "Python": "py"}


@dataclass(frozen=True)
class Pair:
    id: str
    cwe: int
    language: str
    positive: str
    negative: str
    focus: str
    boundary: str


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def from_emitter(emit):
    """Render portable cases to ordinary YAML documents and the same pair format."""
    pairs, rules = {}, defaultdict(list)

    def add(language, cwe, slug, message, body, positive, negative, focus, boundary):
        tag = f"edu-{_SHORT[language]}-{cwe}-{slug}"
        pair = Pair(tag, cwe, language, positive, negative, focus, boundary)
        document = (f"id: {tag}\nlanguage: {language}\nseverity: info\n"
                    f"message: {json.dumps(message, ensure_ascii=False)}\n{dedent(body).strip()}")
        _add(pairs, rules, pair, document)

    emit(add)
    return pairs, dict(rules)


def load_pairs(folder: Path = FIXTURES):
    """Check the repository convention. The CLI is the authoritative YAML parser."""
    pairs, rules = {}, defaultdict(list)
    packs = sorted(p for p in folder.glob("*.yml") if not p.name.startswith("."))
    samples = sorted(p for p in folder.glob("*.json") if not p.name.startswith("."))
    _require(packs and [p.with_suffix(".json") for p in packs] == samples,
             "each syntax pack needs a matching JSON file")
    for pack in packs:
        data = json.loads(pack.with_suffix(".json").read_bytes())
        docs = re.split(r"(?m)^---[ \t]*$", pack.read_text("utf-8").strip())
        _require(isinstance(data, list) and data and len(data) == len(docs), f"unpaired rule in {pack.name}")
        for raw, doc in zip(data, docs, strict=True):
            _add(pairs, rules, Pair(**raw), doc)
    if folder == FIXTURES:
        from .portable import emit

        extra, packs = from_emitter(emit)
        _require(pairs.keys().isdisjoint(extra), "duplicate portable syntax rule")
        pairs.update(extra)
        for language, docs in packs.items():
            rules[language].extend(docs)
    return pairs, dict(rules)


def _add(pairs, rules, pair, doc):
    tag = pair.id
    _require(pair.language in _SUFFIX and type(pair.cwe) is int and pair.cwe > 0,
             f"invalid language or CWE for {tag}")
    prefix = f"edu-{_SHORT[pair.language]}-{pair.cwe}-"
    _require(tag not in pairs and re.fullmatch(prefix + r"[a-z0-9]+(?:-[a-z0-9]+)*", tag),
             f"duplicate or invalid syntax rule {tag}")
    for field, expected in (("id", tag), ("language", pair.language), ("severity", "info")):
        _require(re.findall(rf"(?m)^{field}:[ \t]*(\S+)[ \t]*$", doc) == [expected],
                 f"unexpected {field} for {tag}")
    _require(not re.search(r"(?m)^(?:fix(?:es)?\s*:|---\s*$)", doc), f"unexpected fix or document for {tag}")
    _require(all(isinstance(s, str) and s.strip() and _MARKER not in s and len(s) <= 8192
                 for s in (pair.positive, pair.negative, pair.focus, pair.boundary))
             and pair.positive != pair.negative and pair.positive.count(pair.focus) == 1,
             f"invalid positive, negative or focus for {tag}")
    pairs[tag] = pair
    rules[pair.language].append(doc.strip())


def fingerprint(pairs, rules):
    raw = json.dumps([list(map(vars, pairs.values())), rules], sort_keys=True, ensure_ascii=False)
    return sha256(raw.encode()).hexdigest()


def crlf_pairs(pairs):
    """Change file layout independently of both parsers, without adding rules."""
    result = {}
    for key, pair in pairs.items():
        marker = {"sql": "--", "Python": "#"}.get(pair.language, "//")
        note = marker + " 示例 Ω\n"

        def render(source):
            # A leading comment changes whether a header is present.
            text = source + "\n" + note if pair.cwe in {1115, 1117} else note + "\n" + source + "\n"
            return text.replace("\n", "\r\n")

        focus = pair.focus.replace("\n", "\r\n")
        # These grammars include CR, but not LF, in a line-comment node.
        if pair.language in {"C", "Cpp", "Java", "Python", "Rust", "Go", "sql"} and focus.startswith(marker):
            focus += "\r"
        changed = replace(pair, positive=render(pair.positive), negative=render(pair.negative), focus=focus)
        _require(changed.positive.count(focus) == 1, f"ambiguous CRLF focus for {key}")
        result[key] = changed
    return result


def _terminated(text):
    # Go needs a final newline for some declarations, even without the sentinel.
    return text if text.endswith("\n") else text + "\n"


def _examples(pairs, language):
    ext, marker = _SUFFIX[language]
    examples = {}
    for pair in pairs.values():
        if pair.language != language:
            continue
        for pos, source in ((True, pair.positive), (False, pair.negative)):
            filename = f"F{len(examples):04d}.{ext}"
            end = "\r\n" if source.endswith("\r\n") else "\n"
            examples[filename] = (pair, pos, (_terminated(source) + marker + end).encode())
    return examples


def _check_hits(language, examples, stream: bytes):
    """Check exact UTF-8 spans for the labeled pair only, including every negative."""
    allowed = {p.id: p.cwe for p, _, _ in examples.values()}
    seen, hits, incidental, same_cwe = set(), defaultdict(list), 0, []
    for line in stream.splitlines():
        row = json.loads(line)
        name = row["file"].replace("\\", "/").removeprefix("./")
        _require(name in examples and row["language"] == language and row["severity"] == "info",
                 "unexpected syntax result")
        pair, positive, raw = examples[name]
        span = _span(row, raw)
        rule_id = row["ruleId"]
        if rule_id == "edu-transport":
            _require(name not in seen and row["text"] == _MARKER, "unexpected file marker")
            seen.add(name)
            continue
        _require(rule_id in allowed, "unexpected syntax rule")
        _require(span[1] <= len((pair.positive if positive else pair.negative).encode()),
                 f"rule inspected the marker for {pair.id}")
        if rule_id == pair.id:
            hits[name].append(span)
        else:
            incidental += 1
            if not positive and allowed[rule_id] == pair.cwe:
                same_cwe.append((pair.id, rule_id))
    _require(seen == set(examples), f"missing file marker for {language}")
    kinds, incomplete = {}, {}
    for name, (pair, positive, _) in examples.items():
        # Parse the original example independently of the CLI transport sentinel.
        raw = _terminated(pair.positive if positive else pair.negative).encode()
        view = Inspector({name: raw})
        root = view.evaluator.root_of(name)
        _require(root is not None and not root.has_error, f"invalid syntax in {pair.id} ({name})")
        if not positive:
            _require(not hits[name], f"negative matched {pair.id}")
            continue
        lo = raw.index(pair.focus.encode())
        hi = lo + len(pair.focus.encode())
        _require(hits[name] == [(lo, hi)], f"wrong span or count for {pair.id}: {hits[name]}")
        node = root.named_descendant_for_byte_range(lo, hi)
        fact = view.at(name, lo, hi, facts="syntax")["facts"]["syntax"]
        _require(node is not None and node.byte_range == (lo, hi) and fact.get("kind") == node.type,
                 f"no exact Source Flow node for {pair.id}")
        # A valid syntax node can still lack a complete SQL query summary
        # (for instance, a CREATE TABLE declaration). Never infer that fact.
        if not fact["complete"]:
            incomplete[pair.id] = fact["reasons"]
        kinds[pair.id] = fact["kind"]
    return kinds, incidental, incomplete, same_cwe


def verify(executable, pairs, rules):
    """Scan one temporary directory per language. Nothing in it is executed."""
    found = shutil.which(executable)
    _require(found, "ast-grep executable not found")
    exe = str(Path(found).resolve())
    version = subprocess.run([exe, "--version"], capture_output=True, check=True,
                             text=True, timeout=15).stdout.strip()
    _require(version == "ast-grep 0.51.4", "use ast-grep 0.51.4 for reproducible syntax checks")
    nodes, other, incomplete, overlap = {}, 0, {}, []
    for language, docs in sorted(rules.items()):
        examples = _examples(pairs, language)
        marker = (f"id: edu-transport\nlanguage: {language}\nseverity: info\n"
                  f"message: Fixture marker.\nrule:\n  kind: identifier\n  regex: '^{_MARKER}$'")
        with TemporaryDirectory() as tmp:
            rule = Path(tmp) / "rules.yml"
            rule.write_bytes(("\n---\n".join([*docs, marker]) + "\n").encode())
            root = Path(tmp) / "inputs"
            root.mkdir()
            for name, (_, _, source) in examples.items():
                (root / name).write_bytes(source)
            cmd = [exe, "scan", *arguments(language, Path(tmp)), "--rule", str(rule.resolve()),
                   "--json=stream", "--threads", "1",
                   "--no-ignore", "global", "--no-ignore", "parent", "."]
            run = subprocess.run(cmd, cwd=root, capture_output=True, timeout=60)
            _require(run.returncode == 0, run.stderr.decode(errors="replace")[:1000] or "syntax scan failed")
            kinds, count, partial, neighbors = _check_hits(language, examples, run.stdout)
            nodes.update(kinds)
            other += count
            incomplete.update(partial)
            overlap.extend(neighbors)
    _require(nodes.keys() == pairs.keys(), "incomplete pair coverage")
    return {"astGrep": version, "nodeKinds": dict(sorted(nodes.items())), "otherRuleHits": other,
            "sameCweNegativeHits": sorted([list(row) for row in overlap]),
            "incompleteFacts": dict(sorted(incomplete.items())),
            "pairs": len(pairs), "sha256": fingerprint(pairs, rules)}
