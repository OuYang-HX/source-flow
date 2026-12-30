"""Independent expectations for the tiny drawing exercise. The Java input stays data."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
SRC = HERE / "protocols"
SIZES = [2,20,100,500]
ARMS = ["single","match","double-hit","double-all","cli"]
ROUNDS = 24
RULE = "ui-width"
SCANNER = "5ceda19837666c23f196d802402e17d13ce5b1bc9af3a9fb0d6e5cb8f96568b4"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def encoded(v):
    return (json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":"))+"\n").encode()


def digest(entries):
    return sha(b''.join(name.encode()+b'\0'+sha(v).encode()+b'\n' for name,v in sorted(entries.items())))


def fixtures(size):
    files = {}
    for i in range(size//2):
        package = f"ui{i:04}"
        for name in ("Layout","Panel"):
            original = (SRC/(name+".java")).read_bytes()
            assert original.count(b"package ui;") == 1
            files[f"src/{package}/{name}.java"] = original.replace(
                b"package ui;",f"package {package};".encode())
    return files


# index of each declaration and subsequent read / assignment mentions is fixed by hand.
# Tuples specify class of declaration, spelling and occurrence kinds, in declaration order.
PANEL = [
    ("fixed","Layout.pad(columns)","method_invocation",
     [("local","margin",""),("local","columns","ar")]),
    ("mirrored","row.width","field_access",
     [("local","row","rr"),("local","mirror","r")]),
    ("saved","saved","identifier",
     [("parameter","compact","r"),("local","columns","aara"),("local","saved","r")]),
    ("bounded","size + 2","binary_expression",
     [("parameter","size","rrr")]),
]
CONTROLS = {
    "Unicode": ("final class Unicode {\r\n"
                "  static void 画(int 边) { /* 📐é */ int 幅 = 边; drawWidth(幅); drawWidth(边 + 幅); }\r\n"
                "}\r\n"),
    "Shadow": ("final class Shadow {\n  static void side(Row sheet, int width) { "
               "drawWidth(sheet.width); }\n}\n"),
    "Lambda": ("final class Lambda {\n  static void later(int n) { "
               "Runnable r = () -> drawWidth(n); }\n}\n"),
    "Nested": ("final class Nested {\n  static void inner(boolean ok) { "
               "if (ok) { int x = 1; drawWidth(x); } }\n}\n"),
    "Outside": "final class Outside { static { drawWidth(2); } }\n",
    "Broken": "final class Broken { static void bad() { int edges = ; drawWidth(3); } }\n",
    "NoWidth": "final class NoWidth { /* drawWidth(9) */ static int side() {return 9;} }\n",
    "Quiet": ("final class Quiet {\n  static void dim() {\n"
              "    // ast-grep-ignore: ui-width\n    drawWidth(4);\n  }\n}\n"),
}


def bounds(s, a, b):
    return [len(s[:p].encode()) for p in (a,b)]


def span(s, a, b):
    def point(p):
        return [s[:p].count("\n"), p - s.rfind("\n",0,p) - 1]
    return dict(bytes=bounds(s,a,b), start=point(a), end=point(b))


def record(file, s, expr, status="ok", kind=None, name=None, declarations=()):
    target = f"drawWidth({expr})"
    assert s.count(target) == 1
    lo = s.index(target)
    a = lo+len("drawWidth(")
    b = a+len(expr)
    key = dict(file=file, ruleId=RULE, language="Java", text=target, width=expr,
               at=span(s,lo,lo+len(target)), capture=span(s,a,b))
    detail = dict(status=status)
    if status != "ok":
        return dict(key=key,detail=detail)
    name_at = s.index(" "+name+"(")+1
    method_start = s.rindex("static void ",0,name_at)
    method_end = (s.index("\n    }",lo)+6 if file.endswith("/Panel.java") else s.index("}",lo)+1)
    decls,refs = [],[]
    for role, word, mentions in declarations:
        loc = [method_start+r.start() for r in re.finditer(
            r"(?<![\w.])"+re.escape(word)+r"(?!\w)",s[method_start:method_end])]
        # The "saved" method and local share a spelling.
        loc = [p for p in loc if p != name_at]
        assert len(loc) == 1+len(mentions),(file,word,loc)
        d = bounds(s,loc[0],loc[0]+len(word))
        decls.append(dict(role=role,at=d))
        for mode,p in zip(mentions,loc[1:]):
            refs.append(dict(declaration=d, at=bounds(s,p,p+len(word)),
                             role={"a":"assign","r":"read"}[mode],inside=a<=p<b))
    detail.update(kind=kind, method=bounds(s,method_start,method_end),
                  name=bounds(s,name_at,name_at+len(name)),declarations=decls,
                  references=sorted(refs,key=lambda i:i["at"]))
    return dict(key=key,detail=detail)


def sets():
    data = {str(n):fixtures(n) for n in SIZES}
    data["controls"] = {f"src/{k}.java":v.encode() for k,v in CONTROLS.items()}
    return data


def expected(data):
    all_rows = {}
    for k,files in data.items():
        rows = []
        for file,txt in sorted(files.items()):
            if file.endswith("/Panel.java"):
                rows.extend(record(file,txt.decode(),expr,"ok",kind,name,decls)
                            for name,expr,kind,decls in PANEL)
        all_rows[k]=rows
    def c(f, *args):
        return record("src/"+f+".java", CONTROLS[f], *args)
    unicode_decls = [("parameter","边","rr"),("local","幅","rr")]
    rows = [c("Unicode","幅","ok","identifier","画",unicode_decls),
            c("Unicode","边 + 幅","ok","binary_expression","画",unicode_decls),
            c("Shadow","sheet.width","ok","field_access","side",
              [("parameter","sheet","r"),("parameter","width","")]),
            c("Broken","3","syntax"), c("Lambda","n","unsupported-scope"),
            c("Nested","x","unsupported-scope"), c("Outside","2","outside-method")]
    all_rows["controls"] = sorted(rows,key=lambda v:(v["key"]["file"],v["key"]["at"]["bytes"]))
    return all_rows


def schedule():
    runs=[]
    for i in range(-2,ROUNDS):
        direction="forward" if i%2==0 else "reverse"
        j = (i+2)//2
        groups = ["controls"] if i<0 else []
        offset = j%4
        sizes = SIZES[offset:]+SIZES[:offset]
        for g in groups+[str(n) for n in sizes[::1 if i%2==0 else -1]]:
            r = (j+(["controls"]+list(map(str,SIZES))).index(g))%len(ARMS)
            arms = (ARMS[r:]+ARMS[:r])[::1 if i%2==0 else -1]
            runs.append(dict(round=i, group=g, direction=direction, arms=arms))
    return runs


def setup(directory=None):
    data=sets()
    truth=expected(data)
    release=json.loads((SRC/"release.json").read_text())
    assert release["fixtures"] == {g:digest(v) for g,v in data.items() if g!="controls"}
    m = dict(release=release, scanner=SCANNER, rounds=ROUNDS, arms=ARMS,
             rule=sha((SRC/"width.yml").read_bytes()), lock=sha((HERE/"Cargo.lock").read_bytes()),
             plans=sha(encoded(schedule())), groups={})
    for g,files in data.items():
        m["groups"][g]=dict(files=len(files),bytes=sum(map(len,files.values())),
            digest=digest(files),expected=sha(encoded(truth[g])),matches=len(truth[g]),
            declarations=sum(len(v["detail"].get("declarations",())) for v in truth[g]),
            references=sum(len(v["detail"].get("references",())) for v in truth[g]))
    if directory is not None:
        directory.mkdir()
        for g,files in data.items():
            for name,txt in files.items():
                dest=directory/g/name
                dest.parent.mkdir(parents=True,exist_ok=True)
                dest.write_bytes(txt)
            (directory/g/"files.json").write_bytes(encoded(sorted(files)))
            (directory/g/"truth.json").write_bytes(encoded(truth[g]))
        (directory/"plan.json").write_bytes(encoded(schedule()))
        (directory/"manifest.json").write_bytes(encoded(m))
    return m


if __name__=="__main__":
    print(json.dumps(setup(Path(sys.argv[1])), indent=2))

