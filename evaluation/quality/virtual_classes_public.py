"""Read diagnostic anchors from one pinned LLVM classroom file. No builds or downloads."""
from collections import Counter
from pathlib import Path
import re
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring.review import review
from jstring.review_queue import select
from . import finite_positions as positions, public_cpp_members as upstream
from .replay import _check
from .scaling import digest

FILE = "virtual-class-destructor.cpp"
SHA = "3fb09849db16db087c98476b2028ca9e80f509d543bc58042c098ffac1c81929"
RULES = {"class-cpp":"class_specifier", "struct-cpp":"struct_specifier"}
MESSAGES = {"private and prevents using the type":"private",
            "protected and virtual":"protected-virtual", "public and non-virtual":"public-nonvirtual"}
LABEL = re.compile(r"// CHECK-MESSAGES(-NOT)?: :\[\[@LINE([+-]\d+)\]\]:(\d+): warning: "
                   r"destructor of '(\w+(?:<\w+>)?)' is (.+) \[cppcoreguidelines-virtual-class-destructor\]")


def load(raw):
    upstream._read(raw, "LICENSE.TXT", upstream.LICENSE)
    text = upstream._read(raw, FILE, SHA).decode("ascii")
    lines = text.splitlines(keepends=True)
    labels = {}
    for n, line in enumerate(lines,1):
        if "CHECK-MESSAGES" not in line or "warning:" not in line:
            continue
        m = LABEL.fullmatch(line.rstrip())
        _check(m and m[5] in MESSAGES, "unrecognized diagnostic")
        at = n + int(m[2])
        decl = re.match(r"^(?:class|struct) (\w+)", lines[at-1])
        # Template diagnostics spell a specialization at the primary declaration.
        name = m[4].partition("<")[0]
        _check(decl and decl.start(1)+1==int(m[3]) and decl[1]==name and at not in labels, "label drift")
        if name!=m[4]:
            _check(m[4] in re.sub(r"//[^\n]*","",text), "missing specialization")
        labels[at] = (not m[1], MESSAGES[m[5]])
    _check(len(labels)==28 and sum(v[0] for v in labels.values())==24, "diagnostic count")
    regions = [1] + [i for i, line in enumerate(lines,1) if line.startswith("namespace ")] + [len(lines)+1]
    _check(regions==[1,206,274,334,352], "scope boundaries changed")
    anchors = {n:sum(map(len,lines[:n-1])) for n,line in enumerate(lines,1)
               if re.match(r"^(class|struct) \w+",line)}
    _check(len(anchors)==37 and labels.keys()<=anchors.keys(), "declaration inventory changed")
    views = {"Whole.cpp": (text,1,len(lines)+1)}
    for i,(a,b) in enumerate(zip(regions,regions[1:])):
        # Keep the global dependency prefix, clear peer namespaces in place.
        masked = "".join(l if n<regions[1] or a<=n<b else re.sub(r"[^\n]"," ",l)
                         for n,l in enumerate(lines,1))
        views[f"Part{i}.cpp"] = (masked,a,b)
    return labels, anchors, views


def _collect(file, view, hits, anchors):
    text, a, b = view
    wanted = {pos:line for line,pos in anchors.items() if a<=line<b}
    records = []
    for rule,start,end in hits:
        if start in wanted:
            records.append(dict(file=file,ruleId=rule,text=text[start:end],
                                range=dict(byteOffset=dict(start=start,end=end))))
    report = review(None,{file:text.encode()},records,whole_match=True,
                    facts="class_hierarchy",contract={"model":"destructorAccess"})
    chosen,_ = select(report,"class-hierarchy")
    keep = {id(item) for item in chosen}
    out = {}
    for item in report["items"]:
        side = item["after"]
        line = wanted[side["byteOffset"]["start"]]
        f = side["facts"]["class_hierarchy"]
        status = f["status"]
        answer = f.get("diagnostic") if status=="solved" else "unknown"
        _check(line not in out and answer in {*MESSAGES.values(),"none","unknown"}, "invalid reading")
        out[line] = dict(answer=answer, retained=id(item) in keep, status=status)
    _check(len(out)==len(records), "lost positions")
    for line in wanted.values():
        out.setdefault(line,dict(answer="unknown", retained=True, status="missing"))
    return out


def grade(rows, labels):
    counts = Counter()
    for line, (positive, diagnostic) in labels.items():
        entry = rows[line]
        value = entry["answer"]
        bucket = "warning" if positive else "forbidden"
        counts[bucket] += 1
        counts["retained" if entry["retained"] else "deferred"] += 1
        if value=="unknown":
            counts[bucket+"Unknown"] += 1
            counts["unsafeUnknown"] += int(not entry["retained"])
        else:
            counts[bucket+("Exact" if (value==diagnostic)==positive else "Wrong")] += 1
        if positive:
            counts["missedWarning"] += int(not entry["retained"])
    return dict(counts)


def capture(raw, output):
    labels, anchors, views = load(raw)
    start = perf_counter_ns()
    hits = positions.collect({k:(k,view[0],[]) for k,view in views.items()},RULES)
    locate = perf_counter_ns()-start
    results = {}
    for key, group in (("whole",["Whole.cpp"]),("regions",list(views)[1:])):
        start = perf_counter_ns()
        rows = {}
        for file in group:
            part = _collect(file, views[file], hits[file], anchors)
            _check(rows.keys().isdisjoint(part), "overlapping scopes")
            rows.update(part)
        elapsed = perf_counter_ns()-start
        _check(rows.keys()==anchors.keys(), "incomplete coverage")
        results[key] = dict(counts=grade(rows,labels), reviewNs=elapsed, rows=rows)
    result = dict(source=SHA,commit=upstream.COMMIT,script=digest(Path(__file__)),engine=engine_digest(),
                  locateNs=locate,labels=labels,results=results)
    with output.open("xb") as dst:
        dst.write(upstream.encode(result))
    print({k:v["counts"] for k,v in results.items()})


if __name__=="__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    capture(args.raw,args.output)
