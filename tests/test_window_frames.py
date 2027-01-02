"""Scope boundaries, header agreement and replay of parameter bindings."""
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import _brief
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_review_contract import record
from tests.test_window_snapshots import FACT, OBS, QUEUE, SNAPSHOT, drawings


def read(sources, file, observer=OBS, **opts):
    start = sources[file].encode().index(observer.encode())
    req = Request(file, start, start + len(observer.encode()), FACT, dict(SNAPSHOT, **opts))
    return Inspector(sources).decide(req).answer["facts"][FACT]


class WindowFrames(TestCase):
    def test_native_signatures_include_each_type(self):
        sigs = [("c","h","const char *crop(const char *s, int n)","clip(s,n)",dict(prefix="clip")),
                ("cpp","hpp","std::string crop(std::string s, int n)","s.substr(0,n)",{})]
        for ext, suffix, signature, value, opts in sigs:
            path = "art/page." + ext
            header = "caption." + suffix
            include = f'#include "{header}"\n'
            obs = 'emit(crop("ink", 3))'
            files = {path:include + f"void draw(){{ {obs}; }}",
                     "art/" + header:signature + ";\n",
                     "art/title." + ext:include + signature + " { return " + value + "; }"}
            with self.subTest(ext=ext):
                f = read(files,path,obs,**opts)
                self.assertEqual(f["comparison"], "absent", f.get("reasons"))
                self.assertEqual(f["calls"][0]["scope"]["file"], "art/title." + ext)
                files["art/" + header] = signature.replace("int n", "std::string n" if ext=="cpp" else "const char *n") + ";"
                self.assertEqual(read(files,path,obs,**opts)["comparison"], "unknown")

    def test_other_ecma_named_imports(self):
        page, src, path, helper = next(row for row in drawings() if row[0].endswith(".ts"))
        for ext in ("tsx", "ets"):
            with self.subTest(ext=ext):
                name = page[:-2] + ext
                f = read({name:src,path[:-2]+ext:helper},name)
                self.assertEqual(f["comparison"], "absent", f.get("reasons"))

    def test_siblings_and_nested_scalar_bound(self):
        page = """from caption import crop
from caption import width
def draw():
    title = crop("rose", width("abc")) + crop("ink", 1)
    emit(title)
"""
        helpers = """def width(s: str) -> int:
    return len(s)
def crop(s: str, n: int) -> str:
    return s[:n]
"""
        f = read({"page.py":page,"caption.py":helpers},"page.py")
        self.assertEqual(f["comparison"], "present", f.get("reasons"))
        self.assertEqual((f["originalLength"], f["resultLength"], len(f["calls"])), (7,4,3))
        self.assertEqual([c["end"] for c in f["cuts"]], [3,1])

    def test_shadowed_intrinsic_and_wrong_type(self):
        page = 'from caption import crop\ndef draw():\n    title = crop("rose",4)\n    emit(title)'
        for helper in ("def len(s):\n    return 4\ndef crop(s,n):\n    return s[:len(s)]",
                       "def crop(s:int,n:int)->str:\n    return s[:n]",
                       "def crop(s,n)->int:\n    return s[:n]"):
            self.assertEqual(read({"page.py":page,"caption.py":helper},"page.py")["comparison"], "unknown")

    def test_replay_call_frames_on_each_side(self):
        name = "draw.py"
        src = """def crop(s, n):
    return s[:n]
def draw():
    title = crop("rose", 4) + crop("ink", 3)
    emit(title)
"""
        files, hit = {name:src.encode()}, record(name, src, OBS)
        report = review(files, files, [hit], before_records=[hit], whole_match=True, facts=FACT,
                        contract=dict(SNAPSHOT, helpers="local"))
        self.assertFalse(select(report,QUEUE)[0])
        summary = _brief(report["items"][0]["after"])["facts"][FACT]
        self.assertEqual([c["target"] for c in summary["calls"]], [name,name])
        for side in ("before","after"):
            for edit in ("actual","scope","cross","type","arity","return","anchor","record"):
                with self.subTest(side=side, edit=edit):
                    data = deepcopy(report)
                    f = data["items"][0][side]["facts"][FACT]
                    nodes = f["nodes"]
                    a,b = (n for n in nodes if n["op"] == "invoke")
                    if edit == "actual":
                        nodes[b["first"]]["actual"] = a["arguments"][0]
                    elif edit == "scope":
                        b["scope"]["file"] = "other.py"
                    elif edit == "cross":
                        nodes[b["result"]]["source"] = nodes[a["result"]]["source"]
                    elif edit == "type":
                        b["declared"] = "number"
                    elif edit == "arity":
                        b["arguments"].pop()
                    elif edit == "return":
                        b["result"] = a["result"]
                    elif edit == "anchor":
                        b["first"] = a["first"]+1
                    else:
                        f["calls"].pop()
                    f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
                    self.assertTrue(select(data,QUEUE)[0])
