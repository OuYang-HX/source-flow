"""Scan two in-memory Java drawings, and ask whether changing ink can change a caption."""
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from jstring.review import review
from jstring.review_context import context_json

FILE = "Palette.java"
RULE = Path(__file__).with_name("caption.yml").resolve()
CONTRACT = dict(model="text",selection="argument",question="changes",conditions="local",entry="paint",inputMask=1)
BEFORE = b"""class Palette {
    static void caption(String title) {}
    static void paint(String ink, String paper) {
        if (ink.equals("blue")) {
            caption(ink + paper);
            if (ink.equals("blue")) {
                caption(paper + ink);
            }
            caption(ink.trim());
        }
    }
}
"""
AFTER = BEFORE.replace(b"ink.equals",b"ink.startsWith",1)


def scan_records(folder,source,rule,*,filename=FILE):
    binary = shutil.which(os.environ.get("AST_GREP","ast-grep"))
    if not binary:
        raise RuntimeError("Set AST_GREP to the ast-grep executable")
    if not filename.endswith(".java") or not filename[:-5].isidentifier():
        raise ValueError("expected a simple Java file name")
    (folder/filename).write_bytes(source)
    result = subprocess.run([str(Path(binary).resolve()),"scan","--rule",str(rule),"--json=stream",filename],
                            cwd=folder,capture_output=True,timeout=30,check=True)
    return [json.loads(line) for line in result.stdout.splitlines()]


def scan(folder,source):
    rows = scan_records(folder,source,RULE)
    if len(rows)!=3 or any(r["file"]!=FILE or "TITLE" not in r["metaVariables"]["single"] for r in rows):
        raise ValueError("expected three caption captures")
    return sorted(rows,key=lambda r:r["range"]["byteOffset"]["start"])


def compare(old,new):
    return review({FILE:BEFORE},{FILE:AFTER},new,before_records=old,captures="TITLE",
                  facts="argument_language",contract=CONTRACT)


def example():
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        return compare(scan(folder,BEFORE),scan(folder,AFTER))


if __name__=="__main__":
    report = example()
    for item in report["items"]:
        sides = [item[s]["facts"]["argument_language"]["comparison"] for s in ("before","after")]
        print(FILE,item["after"]["line"],*sides)
    print(json.loads(context_json(report,queue="argument-language"))["queue"])
