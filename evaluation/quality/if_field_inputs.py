"""Independent IFSpec field-to-argument population. Never rescore the return cohort."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from jstring import Inspector, Request
from evaluation.cwe.replay import engine_digest
from . import atlas, branch_probe, finite_positions, if_classroom as roster
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "if_field_inputs"
RULES = {"calls-java":"method_invocation"}
OPTIONS = dict(inputs="parameters-and-fields", writes="local", conditions="definitions")
STORAGE = ("fields", "indexed")


def registration():
    return dict(script=digest(Path(__file__)), roster=roster.registration(), options=OPTIONS,
                storage=list(STORAGE), selector=sha256(finite_positions.render(RULES)).hexdigest())


def panel(parent):
    _, original, excluded = roster.verified(parent)
    cases, labels = {}, {}
    for name in excluded:
        folder = parent / name
        xml = roster.ElementTree.parse(folder / "rifl.xml")
        sources = xml.findall(".//source/*")
        sinks = xml.findall(".//sink/*")
        if not (sources and all(s.tag == "field" for s in sources)
                and len(sinks) == 1 and sinks[0].tag == "parameter"):
            continue
        target = sinks[0]
        assignments = {a.attrib["handle"]: a.attrib["domain"] for a in xml.findall(".//assign")}
        roles = {n: assignments[item.attrib["handle"]] for item in xml.findall(".//assignable")
                 for tag in ("source", "sink") for n in item.findall(".//" + tag + "/*")}
        flows = {(a.attrib["from"], a.attrib["to"]) for a in xml.findall(".//flow")}
        restricted = [(s.get("class"), s.get("name")) for s in sources if roles[s] != roles[target]
                      and (roles[s], roles[target]) not in flows]
        files = list(folder.rglob("*.java"))
        _check(len(restricted) == len(files) == 1 and files[0].stat().st_size <= 262144,
               "unsupported field policy or source size")
        _check(target.get("class") == "java.io.PrintStream" and target.get("parameter") == "1"
               and target.get("method") in {"println(int)", "println(java.lang.String)"}, "different output role")
        k = f"item{roster.NAMES.index(name):02}"
        truth = (folder / "ground-truth.txt").read_bytes().split()[0]
        _check(truth in (b"SECURE", b"INSECURE"), "unknown label")
        labels[k] = dict(positive=truth == b"INSECURE", split=roster.split(name))
        cases[k] = (files[0].read_bytes(), restricted[0], target.get("method").partition("(")[0])
    _check(len(cases) == 10 and not original.keys() & cases.keys() and len(excluded)-len(cases) == 7,
           "changed field-to-parameter population")
    return cases, labels


def _slots(cls, wanted):
    fields = []
    for field in cls.child_by_field_name("body").named_children:
        if field.type != "field_declaration" or not any(
                c.type == "static" for m in field.children if m.type == "modifiers" for c in m.children):
            continue
        fields.extend(d.child_by_field_name("name") for d in field.children_by_field_name("declarator"))
    matches = [i for i,s in enumerate(fields) if s.text.decode() == wanted]
    _check(len(matches) == 1, "ambiguous static field")
    return matches[0], fields[matches[0]].byte_range


def anchors(view, path, source, name):
    root = view.evaluator.root_of(path)
    _check(root and not root.has_error, "invalid classroom syntax")
    owners = [c for c in root.named_children if c.type == "class_declaration"
              and c.child_by_field_name("name").text.decode() == source[0].split(".")[-1]]
    _check(len(owners) == 1, "ambiguous input class")
    cls = owners[0]
    index, declaration = _slots(cls, source[1])
    spans = []
    for fn in cls.child_by_field_name("body").named_children:
        if fn.type != "method_declaration":
            continue
        params = [p for p in fn.child_by_field_name("parameters").named_children if not p.is_extra]
        todo = [fn.child_by_field_name("body")]
        while todo:
            n = todo.pop()
            if n.type in {"class_body", "lambda_expression"}:
                continue
            if n.type == "method_invocation" and n.child_by_field_name("name").text.decode() == name:
                obj = n.child_by_field_name("object")
                args = n.child_by_field_name("arguments")
                _check(obj and b"".join(obj.text.split()) == b"System.out" and args.named_child_count == 1,
                       "unexpected observation syntax")
                # Only the ordinary direct observation is graded as a value-only channel.
                # Calls under control can reveal presence even with a constant argument.
                direct = n.parent.type == "expression_statement" and n.parent.parent == fn.child_by_field_name("body")
                spans.append(dict(span=list(n.byte_range), direct=direct, declaration=list(declaration),
                                  entry=fn.child_by_field_name("name").text.decode(),
                                  mask=1 << (len(params)+index), field=index))
            todo.extend(n.named_children)
    return sorted(spans, key=lambda r: r["span"])


def observe(directory, *, reuse=None):
    cases, labels = panel(directory)
    population = {k+".java": (k, raw.decode(), []) for k,(raw,_,_) in cases.items()}
    times = Counter()
    if reuse is None:
        start = perf_counter_ns()
        hits = finite_positions.collect(population, RULES)
        times["locate"] = perf_counter_ns()-start
    else:
        observations(reuse)
        old = branch_probe.load(reuse / "replies.json.gz", read(reuse / "checks.json")["raw"])
        _check(labels == old["labels"], "changed field labels")
        hits = old["hits"]
    replies = {}
    for k, (raw, source, name) in cases.items():
        path = k+".java"
        view = Inspector({path: raw})
        spans = anchors(view, path, source, name)
        answers = []
        for span in spans:
            if ["calls-java", *span["span"]] not in hits[path]:
                answers.append({})
                continue
            pair = {}
            for storage in STORAGE:
                contract = dict(OPTIONS, entry=span["entry"], inputMask=span["mask"], outputMask=1, storage=storage)
                q = Request(path, *span["span"], "argument_dependency", contract)
                start = perf_counter_ns()
                r = view.decide(q).to_dict()
                times[storage] += perf_counter_ns()-start
                _check(r["reason"] in ("solved", "unsupported", "exhausted"), "unexpected query error")
                pair[storage] = r["answer"]["facts"]["argument_dependency"]
            answers.append(pair)
        # Do not retain method spellings, source texts, or arguments.
        points = [{a:b for a,b in row.items() if a != "entry"} for row in spans]
        if reuse is not None:
            _check(points == old["answers"][k]["points"], "changed field locations")
        replies[k] = dict(points=points, decisions=answers)
    return dict(labels=labels, hits=hits, answers=replies), dict(times)


def score(packet):
    labels, hits, answers = (packet[k] for k in ("labels","hits","answers"))
    _check(len(labels) == 10 and answers.keys() == labels.keys()
           and set(hits) == {k+".java" for k in labels}, "changed field population")
    counts = Counter(candidates=sum(len(v) for v in hits.values()))
    rows = {}
    for k, data in answers.items():
        values, queue = [], []
        missing = not data["points"]
        for span, pair in zip(data["points"],data["decisions"],strict=True):
            counts["expected"] += 1
            found = ["calls-java", *span["span"]] in hits[k+".java"]
            _check(set(pair) == (set(STORAGE) if found else set()), "missing or extra replies")
            if not found:
                missing = True
                continue
            counts["matched"] += 1
            resolved = set()
            for storage, fact in pair.items():
                val = fact["comparison"]
                _check(val in ("absent","present","unknown") and (val != "unknown") == fact["complete"]
                       and fact["complete"] == (fact["status"]=="solved"), "invalid observation")
                if not fact["complete"]:
                    continue
                a,b = span["span"]
                c,d = span["declaration"]
                _check(fact["site"]["byteOffset"] == dict(start=a,end=b)
                       and fact["staticFields"][span["field"]]["byteOffset"] == dict(start=c,end=d)
                       and fact["storage"] == storage and fact["inputMask"] == span["mask"]
                       and all(fact[t] == v for t,v in OPTIONS.items())
                       and bool(fact["dependencies"][0] & span["mask"]) == (val == "present"),
                       "unverified field response")
                resolved.add(val)
            counts["conflicts"] += int(len(resolved)>1)
            value = next(iter(resolved)) if len(resolved) == 1 else "unknown"
            counts["guarded"] += int(not span["direct"])
            values.append(value)
            queue.append(value if span["direct"] or value=="present" else "unknown")

        def combine(items):
            return ("present" if "present" in items else
                    "unknown" if not items or "unknown" in items else "absent")
        decisions = {} if missing else dict(value=dict(comparison=combine(values)),
                                             protected=dict(comparison=combine(queue)))
        rows[k] = dict(status="missing" if missing else "located",decisions=decisions)
    return dict(scan=counts,scores=roster.score(labels, rows, ("value","protected")))


def capture(directory, folder, reuse=None):
    packet, times = observe(directory, reuse=reuse)
    result = score(packet)
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "calls.yml").write_bytes(finite_positions.render(RULES))
    atlas._save(folder / "checks.json", dict(engine=engine_digest(), registration=registration(), timesNs=times,
                raw=branch_probe.save(folder / "replies.json.gz", packet), result=result))
    print(result["scan"], result["scores"]["protected"]["total"])


def observations(folder=ROOT):
    x = read(folder / "checks.json")
    _check(x["registration"] == registration() and (folder/"calls.yml").read_bytes()==finite_positions.render(RULES),
           "changed field selection")
    result = score(branch_probe.load(folder/"replies.json.gz", x["raw"]))
    _check(x["result"] == result, "changed field scoring")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--java-source", type=Path)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--reuse", type=Path)
    parser.add_argument("--verify", type=Path, default=ROOT)
    args = parser.parse_args()
    if args.capture:
        if not args.java_source:
            parser.error("--capture requires --java-source")
        capture(args.java_source, args.capture, args.reuse)
    else:
        print(json.dumps(observations(args.verify),sort_keys=True))
