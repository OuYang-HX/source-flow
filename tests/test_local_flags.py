from collections import Counter
from unittest import TestCase

from evaluation.quality import gouache_go, local_flags_study as study
from jstring import Inspector, Request
from tests.test_event_condition import query


def go_flags(c):
    """Lift the selected expression, leaving parameter writes and other guards intact."""
    src = c["source"].encode()
    start,end = c["start"],c["end"]
    head,separator,body = src[start:end].partition(b" {\n")
    assert head.startswith(b"if ") and separator
    insert = b"tone := "+head[3:]+b"\n\tif b { tone = !tone }\n\t"
    branch = b"if tone != b"+separator+body
    source = src[:start]+insert+branch+src[end:]
    delta = len(source)-len(src)

    def shift(e):
        if e["end"]<=start:
            return e
        assert e["start"]>start+len(head)
        return dict(e,start=e["start"]+delta,end=e["end"]+delta)

    events = list(map(shift,c["contract"]["events"]))
    return dict(c,source=source.decode(),start=start+len(insert),end=end+delta,
                contract=dict(c["contract"],events=events,comparison="condition"))


class LocalFlags(TestCase):
    def test_archived_results_keep_missing_packages_and_controls(self):
        result = study.observations()
        for style in study.STYLES:
            self.assertEqual(result["before"][style],dict(U=240,R=40,retained=280,TP=110,FP=130))
            self.assertEqual(result["after"][style],dict(E=216,U=24,R=40,retained=163,TP=110,FP=13,TN=117))

    def test_go_files_with_package_and_nested_local(self):
        counts = Counter()
        for old in gouache_go.boards():
            c = go_flags(old)
            v = Inspector({c["file"]:c["source"]})
            request = Request(c["file"],c["start"],c["end"],"guarded_events",dict(c["contract"],locals="boolean"))
            item = v.decide(request).to_dict()
            counts[study.assess(c,item)[0]] += 1
        self.assertEqual(counts,dict(E=32,R=8))

    def test_before_and_after_options_are_isolated_on_one_snapshot(self):
        target = "if(u){ draw(); }"
        src = ("function trace(x,y){let u=x; if(y){u=!u;} if(u){paint();} "+target+"}")
        v = Inspector({"Canvas.js":src})
        for local in (False,True,False,True):
            f = query("js",src,target,view=v,booleanInputs=True,**(study.OPTIONS if local else {}))
            self.assertEqual(f["complete"],local)
            if local:
                self.assertEqual((f["status"],f["reachedInputs"]),("all",4))
                self.assertEqual(sorted(w["supportCount"] for w in f["witnesses"]),[2,2])
        self.assertFalse(query("js",src,target,view=v,locals="boolean")["complete"])
        for value in ("bool",True,None,{},["boolean"]):
            with self.assertRaises(ValueError):
                query("js",src,target,view=v,booleanInputs=True,locals=value)

    def test_rows_that_do_not_take_an_arm_retain_values(self):
        target = "if u: draw()"
        for body,expected in [
            ("u = x\n    if y: u = not u","mixed"),
            ("if x: u = y\n    else: u = not y","mixed"),
            ("if x: u = y\n    else: return","mixed"),
            ("u = x\n    if y: u = False\n    if y: u = x","all"),
            ("u = x\n    if y: u = not u\n    else: u = not x","none"),
        ]:
            src = "def trace(x: bool, y: bool):\n    if x: paint()\n    "+body+"\n    "+target
            f = query("py",src,target,locals="boolean")
            self.assertEqual(f["status"],expected,f)
            self.assertEqual(f["reachedInputs"],2 if "return" in src else 4)

    def test_ordinary_phase_and_exit_use_the_same_masks(self):
        src = "void trace(boolean x){ boolean u=x; if(u){paint();} u=!u; if(!u){draw();} }"
        v = Inspector({"A.java":src})
        start = src.index("paint()")
        opts = dict(events=[dict(start=start,end=start+7,next=[1,1])],initial=0,allowed=[1],locals="boolean")
        for phase,mark,expected in [("before","draw()","all"),("exit",src,"mixed")]:
            offset = src.index(mark)
            f = v.assess("A.java",offset,offset+len(mark),fact="guarded_events",
                         contract=dict(opts,phase=phase))["facts"]["guarded_events"]
            self.assertEqual(f["status"],expected,f)

    def test_non_boolean_effects_shadowing_and_cycles_stay_unknown(self):
        for setup in ("if x: u=True","u=ready()","u=x\n    x=not x",
                      "u=x\n    while u: u=not u","u=x\n    u+=1","u=x\n    if False: u=ready()",
                      "\n    ".join(["u=x"]+[f"a{i}=x" for i in range(32)])):
            src = "def trace(x: bool):\n    paint()\n    "+setup+"\n    if u: draw()"
            f = query("py",src,"if u: draw()",locals="boolean")
            self.assertEqual((f["complete"],f["witnesses"]),(False,[]),setup)
        for ext,src in [
            ("java","void trace(boolean x){boolean u=x; if(x){boolean u=x;} paint(); "),
            ("rs","fn trace(x: bool){let u=x; u=!u; paint(); "),
            ("rs","fn trace(x: bool){let u=ready(); paint(); "),
            ("cpp","void trace(bool x){int u=1; paint(); "),
            ("ts","function trace(x:boolean){const u=x; u=!x; paint(); "),
            ("ts","function trace(x:boolean){let u:any=x; paint(); "),
        ]:
            target = "if(u){draw();}"
            f = query(ext,src+target+"}",target,locals="boolean")
            self.assertFalse(f["complete"],(ext,f))
