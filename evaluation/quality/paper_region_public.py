"""Compare a pinned set of Clang teaching assertions. Keep original byte ranges."""
from collections import Counter
from pathlib import Path
import re
from time import perf_counter_ns

from tree_sitter import Parser

from evaluation.cwe.replay import engine_digest
from jstring.languages import grammar
from jstring.review import review
from jstring.review_queue import select
from . import finite_positions as positions, public_cpp_members as upstream
from .replay import _check
from .scaling import digest

FILE = "return-stack-addr.cpp"
SHA = "eb0e376512e40aa324aab3eb62320f3ff0ba52da4df707d68320ee0607877fe4"
RULES = {"return-cpp":"return_statement"}
CONTRACT = dict(model="automatic",minParameter=0,maxParameter=1)


def _descend(node):
    yield node
    for child in node.named_children:
        yield from _descend(child)


def inventory(raw):
    upstream._read(raw,"LICENSE.TXT",upstream.LICENSE)
    code = upstream._read(raw,FILE,SHA)
    text = code.decode("ascii")
    root = Parser(grammar("cpp")).parse(code).root_node
    sites = [n for n in _descend(root) if n.type=="return_statement"]
    _check(len(sites)==45, "different AST inventory")
    labels, omitted = {},{}
    for i,line in enumerate(text.splitlines(),1):
        note = line.partition("//")[2].strip()
        if not note.startswith(("expected-warning","no warning","no-warning")):
            continue
        found = [n for n in sites if n.start_point.row < i <= n.end_point.row+1]
        if not found:
            omitted[i] = "no-return"
            continue
        _check(len(found)==1,"ambiguous label")
        n = found[0]
        bucket = ("address" if "address of stack" in note else "reference" if "reference to stack" in note
                  else "silent" if note.startswith(("no warning","no-warning")) else None)
        _check(bucket, "unmapped warning")
        item = labels.setdefault(n.byte_range,dict(line=n.start_point.row+1, group=bucket, assertions=[]))
        _check(item["group"]==bucket,"contradictory assertions")
        item["assertions"].append(i)
    _check(Counter(v["group"] for v in labels.values())=={"address":23,"reference":1,"silent":4}
           and sum(len(v["assertions"]) for v in labels.values())==29 and len(omitted)==2,
           "assertion inventory changed")
    files = {"Whole.cpp":text}
    isolated, declarations = {},[]
    for node in root.named_children:
        if node.type=="declaration":
            declarations.append(node)
        elif node.type=="function_definition":
            name = f"Function{node.start_point.row+1}.cpp"
            view = bytearray(re.sub(rb"[^\n]",b" ",code))
            for part in [*declarations,node]:
                view[part.start_byte:part.end_byte] = part.text
            files[name] = view.decode("ascii")
            for span in labels:
                if node.start_byte<=span[0]<span[1]<=node.end_byte:
                    _check(span not in isolated,"overlapping regions")
                    isolated[span] = name
    _check(len(files)==30, "changed number of top-level functions")
    return files,labels,omitted,isolated


def grade(rows):
    scores = {}
    for row in rows.values():
        pos = row["group"]!="silent"
        c = scores.setdefault(row["group"],Counter())
        c["sites"] += 1
        c["assertions"] += len(row["assertions"])
        c["kept"] += int(row["kept"])
        c["missed" if pos else "retainedNegative"] += int(pos!=row["kept"])
        if row["answer"]=="unknown":
            c["unknown"] += 1
            c["lostUnknown"] += int(not row["kept"])
        else:
            c["exact" if pos==(row["answer"]=="present") else "wrong"] += 1
    return scores


def _ask(files,hits,labels,mapping):
    rows = {}
    for span,label in labels.items():
        name = mapping.get(span)
        match = ["return-cpp",*span]
        if name is None or match not in hits[name]:
            rows[label["line"]] = dict(label,status="outside" if name is None else "missing",
                                       kept=True,answer="unknown")
            continue
        text = files[name]
        start,end = span
        hit = dict(file=name,ruleId=match[0],text=text[start:end],
                   range=dict(byteOffset=dict(start=start,end=end)))
        report = review(None,{name:text.encode()},[hit],whole_match=True,facts="return_region",contract=CONTRACT)
        kept,_ = select(report,"return-region")
        f = report["items"][0]["after"]["facts"]["return_region"]
        rows[label["line"]] = dict(label,status=f["status"],kept=bool(kept),
                                   answer=f.get("comparison","unknown"))
    _check(len(rows)==len(labels), "lost assertions")
    return dict(rows=rows,counts=grade(rows))


def capture(raw,output):
    files,labels,omitted,isolated = inventory(raw)
    start = perf_counter_ns()
    hits = positions.collect({name:(name,text,[]) for name,text in files.items()},RULES)
    locate = perf_counter_ns()-start
    results = {}
    for mode,mapping in (("whole",{s:"Whole.cpp" for s in labels}),("functions",isolated)):
        start = perf_counter_ns()
        result = _ask(files,hits,labels,mapping)
        results[mode] = dict(result,reviewNs=perf_counter_ns()-start)
    data = dict(commit=upstream.COMMIT,source=SHA,engine=engine_digest(),script=digest(Path(__file__)),
                locateNs=locate,contract=CONTRACT,notReturns=omitted,wholeHits=len(hits["Whole.cpp"]),results=results)
    with output.open("xb") as dst:
        dst.write(upstream.encode(data))
    for mode,result in results.items():
        print(mode,result["counts"])


if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("raw",type=Path)
    p.add_argument("output",type=Path)
    args=p.parse_args()
    capture(args.raw,args.output)
