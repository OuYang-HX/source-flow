"""Hand-labelled local arithmetic, independent of the inspected program facts."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from math import ceil
from statistics import median
from textwrap import dedent


EXTENSIONS = ("c", "cpp", "java", "js", "ts", "tsx", "ets", "go", "rs", "py")

# Version labels are part of the fixture, never part of the submitted source.
# Each read lists every reaching version. The left of +=, -= and ++ is both
# a definition and a read. For example, n[1:0|1] writes 1 and reads 0 or 1.
BODIES = {
    "parameter": """
        return left[0]
    """,
    "literal": """
        let pad[0] = 4
        return pad[0]
    """,
    "pipeline": """
        let tile[0] = left[0] + right[0]
        let row[0] = tile[0] * count[0]
        let width[0] = row[0] + gap[0]
        return width[0]
    """,
    "repeated_operand": """
        let pad[0] = gap[0] + 1
        let width[0] = pad[0] + left[0] + pad[0]
        return width[0]
    """,
    "separate_roots": """
        let tile[0] = left[0] + gap[0]
        let pad[0] = right[0] + gap[0]
        return tile[0] + pad[0]
    """,
    "overwrite": """
        let width[0] = left[0] + gap[0]
        width[1] = right[0]
        return width[1]
    """,
    "saved_value": """
        let width[0] = left[0]
        let prior[0] = width[0]
        width[1] = right[0]
        let delta[0] = width[1] - prior[0]
        return delta[0]
    """,
    "parameter_write": """
        left[1] = left[0] + gap[0]
        return left[1]
    """,
    "compound": """
        let width[0] = left[0]
        width[1:0] += width[0] + gap[0]
        return width[1]
    """,
    "postfix": """
        let width[0] = left[0]
        width[1:0]++
        return width[1]
    """,
    "partial_join": """
        let width[0] = left[0]
        if count[0] > 0
            width[1] = right[0] + gap[0]
        end
        return width[0|1]
    """,
    "full_join": """
        let width[0] = gap[0]
        if count[0] > 0
            width[1] = left[0]
        else
            width[2] = right[0]
        end
        return width[1|2]
    """,
    "early_exit": """
        let width[0] = left[0]
        if count[0] > 0
            width[1] = right[0]
            return width[1]
        end
        let tile[0] = width[0] + gap[0]
        return tile[0]
    """,
    "nested_join": """
        let width[0] = left[0]
        if count[0] > 0
            if gap[0] > 0
                width[1] = gap[0] + right[0]
            else
                width[2:0] += right[0]
            end
        end
        return width[0|1|2]
    """,
    "shadow": """
        let width[0] = left[0]
        let pad[0] = gap[0]
        if count[0] > 0
            let width[1] = right[0]
            pad[1] = width[1] * 2
        end
        return width[0] + pad[0|1]
    """,
    "sibling_blocks": """
        if count[0] > 0
            let width[0] = left[0]
            return width[0]
        else
            let width[1] = right[0]
            return width[1]
        end
    """,
    "running_sum": """
        let width[0] = left[0]
        let turns[0] = count[0]
        while turns[0|1] > 0
            width[1:0|1] += gap[0]
            turns[1:0|1] -= 1
        end
        return width[0|1]
    """,
    "rotation": """
        let row[0] = left[0]
        let col[0] = right[0]
        let turns[0] = count[0]
        while turns[0|1] > 0
            let prior[0] = row[0|1]
            row[1] = col[0|1]
            col[1] = prior[0] + gap[0]
            turns[1:0|1] -= 1
        end
        return row[0|1]
    """,
    "break": """
        let width[0] = left[0]
        let turns[0] = count[0]
        while turns[0|1] > 0
            if turns[0|1] == right[0]
                width[1] = gap[0]
                break
            end
            width[2] = width[0|2] + 1
            turns[1:0|1] -= 1
        end
        return width[0|1|2]
    """,
    "continue": """
        let width[0] = left[0]
        let turns[0] = count[0]
        while turns[0|1] > 0
            turns[1:0|1] -= 1
            if turns[1] == gap[0]
                width[1] = right[0]
                continue
            end
            width[2:0|1|2] += 1
        end
        return width[0|1|2]
    """,
}

# Neither Java nor Python has a nested local shadow in this form. Python
# treats assignments in sibling blocks as writes in the same function scope.
SKIP = {"shadow": {"java", "py"}, "postfix": {"rs", "py"}}
TOKEN = re.compile(r"([a-z]+)\[(\d(?:\|\d)*)(?::(\d(?:\|\d)*))?\]")
Span = tuple[int, int]


@dataclass
class Program:
    scenario: str
    extension: str
    source: str
    reads: dict[Span, tuple[Span, ...]]
    writes: dict[Span, tuple[Span, ...]]

    def closure(self, seed: Span) -> tuple[set[Span], set[Span]]:
        uses, definitions = {seed}, set()
        pending = [seed]
        while pending:
            for write in self.reads[pending.pop()]:
                if write in definitions:
                    continue
                definitions.add(write)
                for operand in self.writes[write]:
                    if operand not in uses:
                        uses.add(operand)
                        pending.append(operand)
        return uses, definitions


def _rows(extension: str, body: str):
    """Render only the syntax. Each row is a header, one write or neither."""
    syntax = {
        "c": ("int {}", "int measure({})", "int "),
        "cpp": ("int {}", "int measure({})", "int "),
        "java": ("int {}", "class Sheet {{ static int measure({})", "int "),
        "js": ("{}", "function measure({})", "let "),
        "go": ("{} int", "package ui\nfunc measure({}) int", ""),
        "rs": ("mut {}: i32", "fn measure({}) -> i32", "let mut "),
        "py": ("{}", "def measure({})", ""),
    }
    param, function, declaration = syntax.get(
        extension, ("{}: number", "function measure({}): number", "let "))
    params = ", ".join(param.format(name + "[0]") for name in ("left", "right", "gap", "count"))
    python = extension == "py"
    yield ("#" if python else "//") + " 布局\n", "other"
    yield function.format(params) + (":\n" if python else " {\n"), "header"
    for line in dedent(body).strip().splitlines():
        code = line.strip()
        prefix = "    " + line[:len(line) - len(line.lstrip())]
        first, _, rest = code.partition(" ")
        role = "other"
        if first in ("if", "while"):
            if extension == "go" and first == "while":
                first = "for"
            if extension not in ("py", "go", "rs"):
                rest = "(" + rest + ")"
            code = first + " " + rest + (":" if python else " {")
        elif first == "else":
            code = "else:" if python else "} else {"
        elif first == "end":
            if python:
                continue
            code = "}"
        else:
            if first == "let":
                code = declaration + (rest.replace(" = ", " := ") if extension == "go" else rest)
            if first not in ("return", "break", "continue"):
                role = "update" if any(op in code for op in ("+=", "-=", "++")) else "write"
            if extension not in ("py", "go"):
                code += ";"
        yield prefix + code + "\n", role
    if not python:
        yield ("} }\n" if extension == "java" else "}\n"), "other"


def render(scenario: str, extension: str) -> Program:
    """Strip the hand labels and keep a two-colour graph in UTF-8 coordinates."""
    pieces, labels, origins, writes = [], {}, {}, {}
    offset = 0
    for line, role in _rows(extension, BODIES[scenario]):
        start = 0
        target = None
        operands = []
        for mark in TOKEN.finditer(line):
            prefix = line[start:mark.start()]
            name, versions, old = mark.groups()
            pieces.extend((prefix, name))
            offset += len(prefix.encode())
            span = (offset, offset + len(name.encode()))
            offset = span[1]
            start = mark.end()
            if role == "header" or (role in ("write", "update") and target is None):
                if "|" in versions or (name, versions) in labels or bool(old) != (role == "update"):
                    raise ValueError(mark.group())
                labels[name, versions] = span
                if role == "header":
                    writes[span] = ()
                    continue
                target = span
                if old is None:
                    continue
                versions = old
            elif old is not None:
                raise ValueError(mark.group())
            origins[span] = [(name, v) for v in versions.split("|")]
            operands.append(span)
        if target is not None:
            writes[target] = tuple(operands)
        pieces.append(line[start:])
        offset += len(line[start:].encode())
    reads = {span: tuple(labels[v] for v in versions) for span, versions in origins.items()}
    return Program(scenario, extension, "".join(pieces), reads, writes)


def corpus() -> list[Program]:
    return [render(name, ext) for name in BODIES for ext in EXTENSIONS
            if ext not in SKIP.get(name, ())]


def fingerprint(programs: list[Program]) -> str:
    rows = [(p.scenario, p.extension, p.source, sorted(p.reads.items()), sorted(p.writes.items()))
            for p in programs]
    return hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()


def _locations(rows: list[dict], size: int) -> set[Span]:
    result = set()
    for row in rows:
        offsets = row["byteOffset"]
        start, end = offsets["start"], offsets["end"]
        if type(start) is not int or type(end) is not int or not 0 <= start < end <= size:
            raise ValueError("invalid byteOffset")
        result.add((start, end))
    return result


def observations(report: dict, fact: str, seed: Span, size: int):
    """Read only public positions. A complete response must select the seed."""
    if type(report["complete"]) is not bool or not isinstance(report["reasons"], list):
        raise ValueError("invalid completion status")
    if not report["complete"]:
        if not report["reasons"]:
            raise ValueError("incomplete without a reason")
        return "unknown", set(), set()
    uses, definitions = report["uses"], report["definitions"]
    if fact == "reaching":
        uses = [uses[i] for i in report["selectedUses"]]
        definitions = [definitions[i] for i in report["reachingDefinitions"]]
    selected = _locations(uses, size)
    if seed not in selected:
        return "unselected", set(), set()
    return "answered", selected, _locations(definitions, size)


def counts(status: str, pool, expected: set[Span], observed: set[Span]) -> Counter:
    """All in-scope labels stay in the denominator, including abstentions."""
    result = Counter(positive=len(expected), negative=len(pool) - len(expected))
    if status == "answered":
        result["tp"] = len(expected & observed)
        result["fn"] = len(expected - observed)
        result["fp"] = len((observed - expected) & pool.keys())
        result["tn"] = result["negative"] - result["fp"]
        result["outside"] = len(observed - pool.keys())
    else:
        result[status + "Positive"] = result["positive"]
        result[status + "Negative"] = result["negative"]
    return result


def _timings(ns: list[int]) -> dict:
    if not ns:
        return {"queries": 0}
    return {"queries": len(ns), "medianUs": round(median(ns) / 1000, 2),
            "p95Us": round(sorted(ns)[ceil(len(ns) * 0.95) - 1] / 1000, 2)}


def evaluate(fact: str, *, details=False, programs=None) -> dict:
    from jstring import Inspector

    if fact not in ("reaching", "slice"):
        raise ValueError(fact)
    if programs is None:
        programs = corpus()
    overall = defaultdict(Counter)
    by_extension = defaultdict(lambda: defaultdict(Counter))
    by_scenario = defaultdict(lambda: defaultdict(Counter))
    cold, warm, rows = [], [], []
    diagnostics = Counter()
    for p in programs:
        path = "sheet." + p.extension
        size = len(p.source.encode())
        for seed in p.reads:
            expected_uses, expected_definitions = p.closure(seed)
            direct = set(p.reads[seed])
            diagnostic = None
            try:
                start = time.perf_counter_ns()
                inspector = Inspector({path: p.source})
                report = inspector.at(path, *seed, facts=fact)["facts"][fact]
                repeat = time.perf_counter_ns()
                replay = inspector.at(path, *seed, facts=fact)["facts"][fact]
                end = time.perf_counter_ns()
                cold.append(repeat - start)
                warm.append(end - repeat)
                if report != replay:
                    raise ValueError("changed on repeat")
                status, uses, definitions = observations(report, fact, seed, size)
                if status == "unknown":
                    diagnostic = str(report["reasons"])
            except Exception as exc:
                status, uses, definitions = "error", set(), set()
                diagnostic = f"{type(exc).__name__}: {exc}"
            if diagnostic:
                diagnostics[diagnostic] += 1
            exact = uses == expected_uses and definitions == expected_definitions
            scores = {
                "roots": Counter(total=1, exact=int(exact), **{status: 1}),
                "uses": counts(status, p.reads, expected_uses, uses),
                "definitions": counts(status, p.writes, expected_definitions, definitions),
            }
            if fact == "reaching":
                scores["direct"] = counts(status, p.writes, direct, definitions)
            for group in (overall, by_extension[p.extension], by_scenario[p.scenario]):
                for key, counter in scores.items():
                    group[key].update(counter)
            if details:
                rows.append({
                    "extension": p.extension, "scenario": p.scenario, "seed": seed,
                    "status": status, "diagnostic": diagnostic, "exact": exact,
                    "direct": sorted(direct), "expectedUses": sorted(expected_uses),
                    "expectedDefinitions": sorted(expected_definitions),
                    "uses": sorted(uses), "definitions": sorted(definitions),
                })
    result = {
        "fact": fact, "sha256": fingerprint(programs), "programs": len(programs),
        "overall": overall, "byExtension": by_extension, "byScenario": by_scenario,
        "diagnostics": diagnostics, "first": _timings(cold), "repeat": _timings(warm),
    }
    if details:
        result["queries"] = rows
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--facts", choices=("reaching", "slice"), required=True)
    parser.add_argument("--details", action="store_true")
    args = parser.parse_args()
    print(json.dumps(evaluate(args.facts, details=args.details), indent=2, sort_keys=True))
