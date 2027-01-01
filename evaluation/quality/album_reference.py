"""Compare a frozen Go path.Clean data table and a separate lexical oracle."""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import posixpath
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from .atlas import _hash
from .replay import _check, _json
from .scaling import HERE, digest, read

GO = "https://raw.githubusercontent.com/golang/go/go1.23.6/src/path/path_test.go"
HASH = "f21e817a5078f5e3c15ac37e7ebad98f34c8fa4849913cc17ae5eae807c73ef2"
ROOT = HERE/"results"/"album_reference"


def source(path):
    data = Path(path).read_bytes()
    _check(sha256(data).hexdigest() == HASH, "expected the unchanged Go 1.23.6 data file")
    block = data.split(b"var cleantests = []PathTest{",1)[1].split(b"\n}",1)[0]
    rows = []
    for line in block.splitlines():
        entry = line.strip()
        if entry and not entry.startswith(b"//"):
            _check(entry.startswith(b"{") and entry.endswith(b"},"), "unexpected Go test row")
            rows.append(json.loads(b"["+entry[1:-2]+b"]"))
    _check(len(rows)==36 and all(len(row)==2 for row in rows), "changed Go test table")
    return rows


def probes():
    # Keep anchor choice separate from component generation. Include empty
    # middle/tail segments, literal dotted names and non-ASCII labels.
    symbols = ("", ".", "..", "sky", "é.a")
    for n in range(6):
        for words in product(symbols, repeat=n):
            if words and not words[0]:
                continue
            body = "/".join(words)
            plain = posixpath.normpath(body)
            climbs = 0
            for item in plain.split("/"):
                if item != "..":
                    break
                climbs += 1
            rooted = posixpath.normpath("/"+body)
            yield "slash", body, ("relative",climbs,plain)
            yield "slash", "/"+body, ("root",climbs,rooted)
            back = body.replace("/", chr(92))
            yield "portable", back, ("relative",climbs,plain)
            yield "portable", chr(92)+body, ("root",climbs,rooted)
            yield "portable", chr(92)*2+body, ("double-root",climbs,"/"+rooted)
            yield "portable", "A:"+back, ("volume",climbs,"A:"+plain)
            yield "portable", "d:/"+back, ("volume-root",climbs,"d:"+rooted)


def run(path):
    from jstring.word_hierarchy import reduce_name
    go = source(path)
    tasks = list(probes())
    start = perf_counter_ns()
    outputs = [reduce_name(key,"slash").clean for key,_ in go]
    result = [tuple(reduce_name(key,style)) for style,key,_ in tasks]
    elapsed = perf_counter_ns()-start
    mismatches = [i for i,(y,row) in enumerate(zip(outputs,go,strict=True)) if y!=row[1]]
    errors = Counter()
    for got, (_,_,want) in zip(result,tasks,strict=True):
        for label,left,right in zip(("anchor","ascents","clean"),got,want,strict=True):
            errors[label] += int(left!=right)
    return dict(script=digest(Path(__file__)), engine=engine_digest(), upstream=HASH,
                inputs=_hash(tasks), results=_hash((outputs,result)), public=len(go), mismatches=mismatches,
                generated=len(tasks), disagreements=dict(errors), timeNs=elapsed)


def observations(root=ROOT):
    a,b = (read(root/(platform+".json")) for platform in ("linux","windows"))
    _check(dict(a,timeNs=b["timeNs"])==b and a["upstream"]==HASH and
           a["script"]==digest(Path(__file__)), "different result or workload")
    probes_ = list(probes())
    _check(len(probes_)==a["generated"] and a["inputs"]==_hash(probes_) and a["public"]==36,
           "changed reference inventory")
    return a


if __name__ == "__main__":
    print(observations())
