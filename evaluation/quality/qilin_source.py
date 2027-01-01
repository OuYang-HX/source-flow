"""Frozen Qilin teaching inputs. Mask answer-bearing names before any analysis."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from tree_sitter import Language,Parser
import tree_sitter_java

from . import atlas,finite_positions,pointer_bench
from .replay import _check

REVISION = "92851612b0a41a6c979efb2d6caac3b282a45077"
SOURCE = "aa97aeae64db1947be3fb28571b0e29b1552c3462cbbb38ce7ee1ded493ef306"
PREFIX = "src/qilin/microben/"
HELPER = PREFIX+"utils/Assert.java"
RULES = {"site-java":"method_invocation"}
LABELS = {b"mayAlias":"alias",b"notAlias":"distinct"}
COUNTS = Counter({("calibration","alias"):63,("calibration","distinct"):28,
                  ("heldout","alias"):31,("heldout","distinct"):26})


def split(path):
    family = path.removeprefix(PREFIX).rsplit("/",1)[0]
    return "heldout" if int(sha256(family.encode()).hexdigest(),16)%3==0 else "calibration"


def _extract(parser,path,src):
    root = parser.parse(src).root_node
    _check(not root.has_error and b"observeQ" not in src and b"unusedXY" not in src,"invalid teaching source")
    masked = bytearray(src)
    cases = []
    for node in pointer_bench.walk(root):
        if node.type in ("line_comment","block_comment"):
            masked[node.start_byte:node.end_byte] = bytes(c if c in (10,13) else 32 for c in node.text)
        if node.type not in ("method_invocation","method_declaration"):
            continue
        name = node.child_by_field_name("name")
        if name.text not in LABELS:
            continue
        replacement = b"observeQ"
        if node.type=="method_declaration":
            _check(path==HELPER,"unexpected observer declaration")
            if name.text==b"notAlias":
                replacement = b"unusedXY"
        else:
            receiver = node.child_by_field_name("object")
            _check(receiver and receiver.text==b"Assert" and path!=HELPER,"unrecognised observer")
            args = node.child_by_field_name("arguments").named_children
            _check(len(args)==2,"changed reference pair")
            direct = all(a.type=="identifier" for a in args)
            cases.append(dict(file=path,span=list(node.byte_range),split=split(path),
                              expected=LABELS[name.text],shape=[a.type for a in args],
                              names=[a.text.decode() for a in args] if direct else None))
        _check(len(replacement)==len(name.text),"changed source position")
        masked[name.start_byte:name.end_byte] = replacement
    src = bytes(masked)
    _check(not parser.parse(src).root_node.has_error and not any(k in src for k in LABELS),
           "masked source invalid or answer visible")
    return src,cases


def inputs(directory):
    root = Path(directory)
    raw = {f.relative_to(root).as_posix():f.read_bytes() for f in sorted((root/"src").rglob("*.java"))}
    encoded = json.dumps(pointer_bench.hashes(raw),sort_keys=True,separators=(",",":")).encode()
    _check(len(raw)==94 and sha256(encoded).hexdigest()==SOURCE,"changed Qilin sources")
    parser = Parser(Language(tree_sitter_java.language()))
    files,cases,population = {},{},{}
    for path,src in sorted(raw.items()):
        masked,labels = _extract(parser,path,src)
        files[path] = masked
        if path==HELPER:
            continue
        name = f"Page{len(population)}.java"
        targets = []
        for label in labels:
            index = str(len(cases))
            cases[index] = dict(label,page=name)
            targets.append(["site-java",*label["span"]])
        _check(targets,"no observer in test")
        population[name] = (path,masked.decode(),targets)
    _check(Counter((r["split"],r["expected"]) for r in cases.values())==COUNTS and len(population)==93,
           "changed label counts")
    return files,cases,population


def inventory(files,cases,population,hits):
    scan,_ = finite_positions.account(population,RULES,hits)
    return dict(source=SOURCE,revision=REVISION,masked=atlas._hash(pointer_bench.hashes(files)),
                scan=scan,cases={k:dict(id=k,**{i:v for i,v in c.items() if i!="names"},
                located=["site-java",*c["span"]] in hits[c["page"]]) for k,c in cases.items()})


def locate(directory):
    files,cases,population = inputs(directory)
    hits = finite_positions.collect(population,RULES)
    return inventory(files,cases,population,hits),hits
