"""Static replay of a pinned public SQLLineage test roster. No project code runs."""
import argparse
import ast
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring import Inspector, Request
from . import finite_positions as positions
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "public_lineage"
REV = "adca5a3458486ac79bfbf1823b34438f556be2b2"
FILES = {
    "tests/sql/column/test_column_select_case_when.py": "4f195972f6614758a6c640589272c8965e46012539194fcc9fe63e9007c2b8fc",
    "tests/sql/column/test_column_select_cast.py": "e001e0bb31984912f69b8f25d1777eefe267b0c01fd1f1436e027a509484f581",
    "tests/sql/column/test_column_select_column.py": "bf9c900cf59dcfa8312e478c714e8b139e1e6fd950db881b9fb838d6153d8d18",
    "tests/sql/column/test_column_select_expression.py": "91409a1863ec97fe86524801ee0adfae18a56f7c4e38ec2994fd8302553d3162",
    "tests/sql/column/test_column_select_from_cte.py": "67f87e7007460b1126809e9417f0c0fd249d8b8756a2af3a02c05c64c6c3a654",
    "tests/sql/column/test_column_select_from_join.py": "1a9892cfcc1999988de26112ae23d1650121da87ff349702a7d85a5d8e9a9cba",
    "tests/sql/column/test_column_select_from_subquery.py": "22db2fb5c6fad0400f332d9ba832856f3b0d43ef223bdae5b1af44b32e1e2145",
    "tests/sql/column/test_column_select_function.py": "e15a9c8a103a2aabea75ab77cf9b9ecf6ad0eb9e48ed22efb4b104f88a2ac0e4",
    "tests/sql/column/test_column_select_lateral_alias_ref.py": "79936e2eaf2dc5a301c22f6c195e4aeae1ef48169e3ad533ffae83913790188e",
    "tests/sql/column/test_column_select_union.py": "db3676792cebacc20c2ecdab78ac6b6e9ce6c2febe2c2bdc80cafa46c8c6b9a7",
    "tests/helpers.py": "602f3e05ca9fe0547307c526a218976505a9c8a1377b97c059005cfda726c357",
    "LICENSE": "feb87a2e0c305de3464cc44077da5393c52d8ca6362d37427157d04ec6f4510d"
}
RULE = "lineage-sql"
RULES = {RULE: "statement"}
FACT = "sql_lineage"


def _hash(o):
    return sha256(_json(o)).hexdigest()


def _tuple(node):
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == "ColumnQualifierTuple" and not node.keywords and len(node.args) == 2
            and all(isinstance(p, ast.Constant) and type(p.value) is str for p in node.args)):
        return None
    return [arg.value.lower() for arg in reversed(node.args)]


def _example(call, literals):
    if (len(call.args) not in (1, 2) or any(k.arg not in {"test_sqlparse", "test_sqlfluff"}
            or not isinstance(k.value, ast.Constant) or type(k.value.value) is not bool for k in call.keywords)):
        return "external-configuration", ()
    arg = call.args[0]
    src = literals.get(arg.id) if isinstance(arg, ast.Name) else arg
    if not isinstance(src, ast.Constant) or type(src.value) is not str:
        return "dynamic-text", ()
    if len(call.args) == 2 and not isinstance(call.args[1], ast.List):
        return "dynamic-label", ()
    edges = set()
    for pair in (call.args[1].elts if len(call.args) == 2 else ()):
        if not isinstance(pair, ast.Tuple) or len(pair.elts) != 2:
            return "dynamic-label", ()
        start, end = map(_tuple, pair.elts)
        if not start or not end:
            return "unqualified-label", ()
        edges.add(_hash(start + end))
    return "eligible", (src.value, sorted(edges))


def roster(folder):
    rows, population, functions = {}, {}, 0
    for path, expected in FILES.items():
        source = folder / Path(path).name
        _check(digest(source) == expected, "unexpected fixture revision")
        if not source.name.startswith("test_"):
            continue
        tree = ast.parse(source.read_bytes())
        for fn in tree.body:
            if not isinstance(fn, ast.FunctionDef) or not fn.name.startswith("test_"):
                continue
            functions += 1
            env = {}
            for stmt in fn.body:
                if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
                    env[stmt.targets[0].id] = stmt.value
                for call in ast.walk(stmt):
                    if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
                            and call.func.id == "assert_column_lineage_equal"):
                        continue
                    token = f"{source.name}#L{call.lineno}"
                    _check(token not in rows, "duplicate assertion site")
                    rec = rows[token] = {}
                    if fn.decorator_list or not isinstance(stmt, ast.Expr) or stmt.value != call:
                        rec.update(status="decorated-or-nested")
                        continue
                    reason, items = _example(call, env)
                    rec.update(status=reason)
                    if items:
                        text, edges = items
                        fingerprint = _hash(" ".join(text.split()).lower())
                        name = f"Sample{len(population)}.sql"
                        population[name] = (token, text, [])
                        rec.update(input=_hash(text), file=name, expected=edges,
                                   split="heldout" if int(fingerprint[0], 16) % 4 == 0 else "calibration")
    _check(len(rows) == 121 and functions == 91, "changed static denominator")
    return rows, population


def _pick(hits):
    outer = [(a, b) for rule, a, b in hits if rule == RULE
             and all(a <= start and end <= b for _, start, end in hits)]
    return outer[0] if len(outer) == 1 else None


def endpoints(src, fact):
    def name(point):
        span = point["byteOffset"]
        return src[span["start"]:span["end"]].decode().lower()
    target = name(fact["target"]) if fact.get("target") else ""
    return sorted({_hash([name(item["table"]), name(item["column"]), target, name(out["label"])])
                   for out in fact["outputs"] for item in out["sources"]})


def score(packet):
    rows, answers, hits = (packet[k] for k in ("roster", "answers", "hits"))
    roster_counts = Counter(r["status"] for r in rows.values())
    eligible = {k for k in rows if rows[k]["status"] == "eligible"}
    _check(len(rows) == 121 and set(answers) == eligible
           and set(hits) == {rows[k]["file"] for k in eligible}, "missing observations")
    groups = dict(total=Counter(), calibration=Counter(), heldout=Counter())
    for k in sorted(eligible):
        row, ans = rows[k], answers[k]
        loc = _pick(hits[row["file"]])
        expected = set(row["expected"])
        actual = set(ans["actual"])
        found = ans["status"] == "solved"
        _check(ans["status"] in {"solved", "unsupported", "exhausted", "unlocated"}
               and bool(loc) == (ans["status"] != "unlocated") and (found or not actual),
               "invalid observation")
        for key in ("total", row["split"]):
            c = groups[key]
            c.update(inputs=1, expected=len(expected), located=int(bool(loc)))
            c[ans["status"]] += 1
            if found:
                c.update(exact=int(expected == actual), wrong=int(expected != actual),
                         tp=len(actual & expected), fp=len(actual - expected), fn=len(expected - actual))
            else:
                c.update(unknown=1, unresolved=len(expected))
    return dict(roster=roster_counts, groups=groups)


def registration():
    return dict(source=REV, files=FILES, adapter=digest(Path(__file__)), locator=digest(Path(positions.__file__)),
                selector=sha256(positions.render(RULES)).hexdigest())


def capture(folder, destination):
    rows, population = roster(folder)
    start = perf_counter_ns()
    hits = positions.collect(population, RULES)
    mid = perf_counter_ns()
    answers = {}
    for name, (token, source, _) in population.items():
        span = _pick(hits[name])
        if not span:
            answers[token] = dict(status="unlocated", actual=[])
            continue
        data = source.encode()
        reply = Inspector({name: data}).decide(Request(name, *span, FACT)).to_dict()
        status = reply["reason"]
        _check(status in ("solved", "unsupported", "exhausted", "invalid_source"), "unexpected lineage decision")
        fact = reply["answer"]["facts"][FACT] if status == "solved" else None
        answers[token] = dict(status=status, actual=endpoints(data, fact) if fact else [])
    end = perf_counter_ns()
    packet = dict(roster=rows, hits=hits, answers=answers)
    checks = dict(engine=engine_digest(), registration=registration(), receipt=_hash(packet), scores=score(packet),
                  timesNs=dict(locate=mid-start, evaluate=end-mid))
    destination.mkdir(parents=True, exist_ok=False)
    (destination / "observations.json").write_bytes(_json(packet))
    (destination / "checks.json").write_bytes(_json(checks))
    (destination / "statements.yml").write_bytes(positions.render(RULES))


def observations(folder=ROOT):
    checks = read(folder / "checks.json")
    packet = read(folder / "observations.json")
    _check(checks["registration"] == registration() and _hash(packet) == checks["receipt"]
           and (folder / "statements.yml").read_bytes() == positions.render(RULES), "changed inputs")
    counts = score(packet)
    _check(counts == checks["scores"], "changed scoring")
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--verify", type=Path, default=ROOT)
    args = parser.parse_args()
    if args.capture:
        if not args.fixtures:
            parser.error("--capture requires --fixtures")
        capture(args.fixtures, args.capture)
    else:
        print(json.dumps(observations(args.verify), sort_keys=True))
