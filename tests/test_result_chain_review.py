"""An unchanged drawing call can have a different checking obligation in the base."""
from copy import deepcopy
import json
from unittest import TestCase

from jstring.result_use import _tag
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_review_contract import record


FILE,BOARD = "art/Ink.java","art/Board.java"
FACT,QUEUE = "result_use","result-use"
OPT = dict(property="unchecked",callers="snapshot",receiver="qualified")
TARGET = "canvas.marker(n)"
SOURCES = {
    FILE:b"""package art;
class Ink {
    static int color(int n) {
        int code = canvas.marker(n);
        if (n == 0) {
            if (code < 0) { return 1; }
            return 2;
        }
        return code;
    }
}
""",
    "art/Bar.java":b"""package art;
class Bar {
    static int label(int n) {
        int result = Ink.color(n);
        int copy = result;
        result = 0;
        return copy;
    }
}
""",
    BOARD:b"""package art;
class Board {
    static void paint(int x) {
        if (Bar.label(x) != 0) { return; }
    }
}
""",
}


def paired(new):
    row = record(FILE,SOURCES[FILE].decode(),TARGET)
    return review(SOURCES,new,[row],before_records=[row],facts=FACT,whole_match=True,contract=OPT)


class CallerQueue(TestCase):
    def test_deleted_caller_check(self):
        before = paired(SOURCES)
        f = before["items"][0]["after"]["facts"][FACT]
        self.assertEqual(f["comparison"],"absent",f.get("reasons"))
        self.assertEqual(len(f["frames"]),3)
        self.assertFalse(select(before,QUEUE)[0])
        edited = paired({**SOURCES,BOARD:SOURCES[BOARD].replace(b"if (Bar.label(x) != 0) { return; }",b"Bar.label(x);")})
        self.assertTrue(select(edited,QUEUE)[0])
        info = json.loads(context_json(edited,queue=QUEUE))["items"][0]["after"]["facts"][FACT]
        self.assertEqual(info["uncheckedExits"],[dict(file=BOARD,line=4,kind="discard")])
        self.assertEqual({p["file"] for p in info["uncheckedPath"]},set(SOURCES))
        self.assertNotIn("canvas",str(info))

    def test_missing_caller_or_malformed_graph_is_not_closed(self):
        self.assertTrue(select(paired({k:v for k,v in SOURCES.items() if k!=BOARD}),QUEUE)[0])
        stable = paired(SOURCES)
        for side in ("before","after"):
            for part in ("orphan","cycle","arity","owner","checks","event"):
                report = deepcopy(stable)
                f = report["items"][0][side]["facts"][FACT]
                first,middle,last = f["frames"]
                if part=="orphan":
                    middle["callers"] = []
                elif part=="cycle":
                    middle["callers"] = [0]
                elif part=="arity":
                    middle["arity"] += 1
                elif part=="owner":
                    last["site"]["file"] = FILE
                elif part=="checks":
                    f["checks"] = []
                else:
                    middle["events"][-1]["kind"] = "exit"
                f["resultTag"] = _tag(f)
                self.assertTrue(select(report,QUEUE)[0],part)

    def test_rust_tail_result_is_forwarded(self):
        path = "src/lib.rs"
        src = """fn color(x: i32) -> i32 { marker(x) }
fn paint(x: i32) { if color(x) != 0 { return; } }
"""
        report = review(None,{path:src.encode()},[record(path,src,"marker(x)")],facts=FACT,whole_match=True,
                        contract=dict(property="unchecked",callers="snapshot"))
        self.assertFalse(select(report,QUEUE)[0])
