"""Label-blind measurements for the pinned Java classroom corpus."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from jstring import Inspector
from jstring.structure import enclosing

from . import experiment, operations

PACKAGE = "suite-package"
ARGUMENT = "suite-argument"
GUARDS = {r.replace("juliet-", "guard-"): c for r, c in experiment.RULE_IDS.items()}
CATEGORIES = {**experiment.RULE_IDS, **GUARDS, **operations.RULE_IDS}


def rule_text() -> str:
    """Run every rule on every input, including a second, narrower baseline."""
    def read(name):
        return (experiment.RULES / f"{name}.yml").read_text(encoding="utf-8")
    guarded = read("guarded").replace("id: juliet-", "id: guard-")
    return "\n---\n".join([read("probes"), read("basic"), guarded, read("operations")])


@dataclass(frozen=True, order=True, slots=True)
class Capture:
    start: int
    end: int
    rule: str


@dataclass(frozen=True, slots=True)
class Observation:
    file: int
    method: int
    line: int
    site: Capture
    signal: str
    guarded: bool
    positive_guard: bool = False


def parse_records(stream: bytes, sources: dict[str, bytes]) -> dict[str, list[Capture]]:
    matches = defaultdict(set)
    for line in stream.splitlines():
        row = json.loads(line)
        try:
            file = row["file"].replace("\\", "/").removeprefix("./")
            rule = row["ruleId"]
            if row["language"] != "Java" or rule not in (*CATEGORIES, PACKAGE, ARGUMENT):
                raise ValueError("unexpected rule or language in suite result")
            raw = sources[file]
            start, end = experiment._span(row, raw)
            if rule in CATEGORIES:
                lo, hi = experiment._span(row["metaVariables"]["single"]["V"], raw)
                if not start <= lo < hi <= end:
                    raise ValueError("operand outside rule match")
                start, end = lo, hi
        except (KeyError, AttributeError, TypeError) as exc:
            raise ValueError("invalid ast-grep suite record") from exc
        site = Capture(start, end, rule)
        if site in matches[file]:
            raise ValueError("duplicate suite capture")
        matches[file].add(site)
    for file in sources:
        if sum(s.rule == PACKAGE for s in matches[file]) != 1:
            raise ValueError(f"missing or repeated package declaration for {file}")
        for s in matches[file]:
            if s.rule in GUARDS and Capture(s.start, s.end, s.rule.replace("guard-", "juliet-")) not in matches[file]:
                raise ValueError("guarded baseline added a position")
    return {f: sorted(sites) for f, sites in matches.items()}


def scan(exe: str, rules: Path, root: Path, sources: dict[str, bytes]):
    command = [exe, "scan", "--rule", str(rules.resolve()), "--json=stream", "--threads", "1",
               "--no-ignore", "global", "--no-ignore", "parent", "."]
    result = subprocess.run(command, cwd=root, capture_output=True, timeout=180)
    if result.returncode:
        raise ValueError(result.stderr.decode(errors="replace") or "ast-grep scan failed")
    return parse_records(result.stdout, sources)


def _argument(facts: dict) -> str:
    # A challenge to the blanket 'constant == safe' shortcut. This signal
    # never influences the typed exercise decisions.
    for key in ("state", "value"):
        v = facts.get(key, {})
        if (v.get("complete") is True and "value" in v
                and v.get("kind") in {"integer", "boolean", "string", "null"}):
            return f"fixed:{key}:{v['kind']}"
    return "unresolved"


def inspect(sources: dict[str, bytes], captures: dict[str, list[Capture]]):
    """One isolated source snapshot per test case, all its files together."""
    view = Inspector(sources)
    observations = []
    roots = []
    for index, file in enumerate(sources):
        root = view.evaluator.root_of(file)
        if root is None or root.has_error:
            raise ValueError(f"invalid Java source in fixture {file}")
        roots.append(root)
        entries = captures[file]
        marker, = (s for s in entries if s.rule == PACKAGE)
        marker_syntax = view.at(file, marker.start, marker.end, facts="syntax")["facts"]["syntax"]
        if marker_syntax.get("kind") != "package_declaration" or marker_syntax.get("complete") is not True:
            raise ValueError("Java package disagrees between parsers")
        guarded = {(s.start, s.end, GUARDS[s.rule]) for s in entries if s.rule in GUARDS}
        observed = [s for s in entries if s.rule not in GUARDS and s.rule != PACKAGE]
        if not observed:
            continue
        spans = list(dict.fromkeys((s.start, s.end) for s in observed))
        rows = view.at_many(file, spans, facts="state,constraints,value")
        facts = {}
        for (lo, hi), row in zip(spans, rows, strict=True):
            if row.get("byteOffset") != {"start": lo, "end": hi}:
                raise ValueError("suite capture and Source Flow byte ranges disagree")
            facts[lo, hi] = row["facts"]
        for s in observed:
            node = view.evaluator.exact_node(file, s.start, s.end)
            if node is None or node.type != "identifier":
                raise ValueError("expected an exact identifier")
            data = facts[s.start, s.end]
            if s.rule == ARGUMENT:
                signal = _argument(data)
            elif s.rule in operations.RULE_IDS:
                signal = operations.disposition(s.rule, node, data)
            else:
                signal = experiment.disposition(CATEGORIES[s.rule], data)
            active = s.rule not in experiment.RULE_IDS or (s.start, s.end, CATEGORIES[s.rule]) in guarded
            guard = s.rule == "op-size" and operations.positive_size_guard(node)
            observations.append(Observation(index, enclosing(node).start_byte, node.start_point.row + 1,
                                            s, signal, active, guard))
    return tuple(roots), observations


def decisions(observations: list[Observation], guarded: bool):
    """Defer multi-site cases at method/category granularity, before scoring."""
    items = [o for o in observations if o.site.rule != ARGUMENT and (not guarded or o.guarded)]
    def group(o):
        return o.file, o.method, CATEGORIES[o.site.rule]
    counts = Counter(map(group, items))
    for o in items:
        if not o.signal.startswith(("keep:", "drop:")):
            raise ValueError("invalid disposition")
        action = o.signal
        if o.signal.startswith("drop:") and counts[group(o)] > 1:
            action = "keep:multi-site"
        elif o.site.rule == "op-size" and o.signal.startswith("drop:") and not o.positive_guard:
            action = "keep:length-check"
        yield o, action


def fingerprint(observations: list[Observation]) -> str:
    """A stable digest even for sites outside the labeled scenarios."""
    entries = [[o.file, o.method, o.line, o.site.start, o.site.end, o.site.rule, o.signal, o.guarded,
                o.positive_guard]
               for o in observations]
    return sha256(json.dumps(entries, separators=(",", ":")).encode()).hexdigest()
