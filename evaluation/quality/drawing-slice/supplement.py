"""Check the archived drawing evidence and a separate boundary cohort."""
import copy
import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def boundaries():
    cases = {}
    for over in (0, 1):
        def add(name, body, count, args="int n"):
            text = "class Canvas { void f(" + args + "){" + body + "drawWidth(n);} }"
            if name == "bytes":
                text = text.replace("{ void", " " * (4096 + over - len(text)) + "{ void")
            cap = text.index("drawWidth(") + 10
            cases[name + ("_over" if over else "_at")] = dict(
                source=text, cap=[cap, cap+1],
                status="Exhausted" if over else "Solved",
                definitions=None if over else count)
        add("bytes", "", 1)
        add("parameters", "", 1, "int n" + "".join(",int b%d" % i for i in range(15+over)))
        add("depth", "n=n" + "+1" * (16+over) + ";", 2)
        add("statements", "n=1;" * (63+over), 1)
        add("definitions", "n=n+b;" * (62+over), 64, "int n,int b")
    return cases


def index(rows):
    items = {x["id"]: x for x in rows}
    require(len(items) == len(rows), "duplicate ID")
    return items


def span(row):
    b = row["byteOffset"]
    return [b["start"], b["end"]]


def compare(record, hit):
    s, r = record["slice"], record["reaching"]
    for facts, key in ((s, "roots"), (r, "selectedUses")):
        require(facts["complete"] is True, "incomplete")
        root, = facts[key]
        use = index(facts["uses"])[root]
        require(span(use) == hit["cap"], "capture")
        require(use["mayBeUnassigned"] is False, "unassigned")
        target, = use["definitions"]
        if facts is r:
            require(r["reachingDefinitions"] == [target], "inconsistent reaching")
        require(span(index(facts["definitions"])[target]) == hit["last"], "root disagreement")
    uses = index(s["uses"])
    defs = index(s["definitions"])

    def edge(i):
        u = uses[i]
        require(u["mayBeUnassigned"] is False, "unassigned input")
        target, = u["definitions"]
        return [span(u), span(defs[target])]

    graph = sorted([span(d), d["kind"] == "parameter",
                    sorted(edge(i) for i in d["inputUses"])] for d in defs.values())
    require(graph == hit["graph"], "graph")


def controls(records, cases):
    rejected = []
    for reason, key in (("root disagreement", "kill"), ("inconsistent reaching", "kill"),
                        ("unassigned", "plain"), ("incomplete", "plain")):
        row = copy.deepcopy(records[key][0])
        r = row["reaching"]
        use = index(r["uses"])[r["selectedUses"][0]]
        if key == "kill":
            old = min(span(d) for d in r["definitions"] if d["kind"] == "assignment")
            previous, = [d["id"] for d in r["definitions"] if span(d) == old]
            r["reachingDefinitions"] = [previous]
            if reason == "root disagreement":
                use["definitions"] = [previous]
        elif reason == "unassigned":
            use["mayBeUnassigned"] = True
        else:
            r["complete"] = False
        try:
            compare(row, cases[key]["hits"][0])
        except ValueError as exc:
            require(str(exc) == reason, "unexpected rejection")
            rejected.append(reason)
        else:
            raise ValueError("accepted " + reason)
    return rejected


def baseline():
    # Pin the original manifest before using any of its paths.
    manifest = (HERE / "SHA256SUMS").read_bytes()
    require(hashlib.sha256(manifest).hexdigest() == "65fc95ad37572c30f0068e92ab5a23db5e028a1804126cf029d785a0260780c2", "original manifest")
    for line in manifest.decode().splitlines():
        digest, name = line.split()
        require(hashlib.sha256((HERE / name).read_bytes()).hexdigest() == digest, name)
    # The historical verifier uses asserts. Ignore inherited PYTHONOPTIMIZE
    # and explicitly start a fresh interpreter without -O.
    replay = subprocess.check_output([sys.executable, "-E", "-X", "utf8", "-B", "verify.py"], cwd=HERE)
    require(json.loads(replay) == json.loads((HERE / "result.json").read_bytes()), "result drift")
    cases = json.loads((HERE / "cases.json").read_bytes())
    records = json.loads((HERE / "run/python.json").read_bytes())
    count = 0
    for key, case in cases.items():
        require(len(records[key]) == len(case["hits"]), "capture count")
        for record, hit in zip(records[key], case["hits"]):
            if hit["status"] == "Solved":
                compare(record, hit)
                count += 1
    require(count == 9, "baseline population")
    return dict(original_equal=count, rejected=controls(records, cases))


def read_rows(raw):
    lines = raw.splitlines()
    require(len(lines) == 51, "boundary run length")
    digest = hashlib.sha256(lines[-1]).hexdigest()
    for j, line in enumerate(lines[:-1]):
        row = json.loads(line)
        pair = j // 2
        again = bool(j % 2) != (pair > 0 and pair % 2 == 0)
        require(row["round"] == pair and row["again"] is again, "pair order")
        require(row["sha256"] == digest and row["ns"] > 0, "boundary evidence")
    return json.loads(lines[-1])


def expected_graph(name, text):
    # All new snippets are ASCII. Offsets identify individual letters.
    def letter(i):
        return [i, i+1]

    last = letter(text.index("int n") + 4)
    graph = [[last, True, []]]
    if name == "statements_at":
        last = letter(text.rindex("n=1;"))
        graph = [[last, False, []]]
    elif name == "depth_at":
        start = text.index("n=n+")
        graph.append([letter(start), False, [[letter(start+2), last]]])
        last = letter(start)
    elif name == "definitions_at":
        other = letter(text.index("int b") + 4)
        graph.append([other, True, []])
        start = text.index("n=n+b;")
        for i in range(62):
            pos = start + i * len("n=n+b;")
            graph.append([letter(pos), False, [[letter(pos+2), last], [letter(pos+4), other]]])
            last = letter(pos)
    return last, graph


def check_rows(rows):
    cases = boundaries()
    require(rows.keys() == cases.keys(), "boundary cohort")
    summary = {}
    for name, case in cases.items():
        row, = rows[name]
        require(row["cap"] == case["cap"] and row["status"] == case["status"], name)
        if case["definitions"] is None:
            require(set(row) == {"cap", "status"}, name)
        else:
            last, graph = expected_graph(name, case["source"])
            require(len(graph) == case["definitions"], name)
            require(row["last"] == last and row["graph"] == graph, name)
        summary[name] = row["status"]
    return summary


if __name__ == "__main__":
    if sys.argv[1:] == ["--cases"]:
        print(json.dumps(boundaries(), indent=2))
    elif not sys.argv[1:]:
        report = baseline()
        require(json.loads((HERE / "boundary-cases.json").read_bytes()) == boundaries(), "cases")
        report["additional"] = check_rows(read_rows((HERE / "boundary-run.jsonl").read_bytes()))
        require(json.loads((HERE / "supplement-result.json").read_bytes()) == report, "report drift")
        print(json.dumps(report, indent=2))
    else:
        raise SystemExit("usage: supplement.py [--cases]")
