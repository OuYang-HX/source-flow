"""Evidence and caller identity across privately owned, ordered text containers."""
from copy import deepcopy
from unittest import TestCase

from jstring.review import review
from jstring.review_queue import select
from jstring.shape_schema import digest
from jstring.text_links import tag
from tests.test_linked_accumulators import FILES,FRAME,LANGUAGE,OPEN,PANEL,SOURCES,observe
from tests.test_review_contract import record


def panels():
    yield {"art/Board.java":"""package art;
class Board {
    static void draw(String tone){
        StringBuilder parts = new StringBuilder("tea");
        StringBuilder brush = parts;
        brush.append(tone);
        String saved = parts.toString();
        Panel.paint(saved);
    }
}""","art/Panel.java":"package art; class Panel { static void paint(String title){ emit(title); } }"}, "art/Panel.java"
    for ext in ("js","ts","tsx","ets"):
        t = "" if ext=="js" else ": string"
        yield {"art/board."+ext:'import {paint} from "./panel";\nexport function draw(tone'+t+'){ const parts = ["tea"]; const brush = parts; brush.push(tone); const saved = parts.join(""); paint(saved); }',
               "art/panel."+ext:"export function paint(title"+t+") { emit(title); }"},"art/panel."+ext
    yield {"art/board.go":"""package art
import "strings"
func draw(tone string){
 var brush strings.Builder
 brush.WriteString("tea")
 brush.WriteString(tone)
 saved := brush.String()
 paint(saved)
}""","art/panel.go":"""package art
func paint(title string){emit(title)}
"""}, "art/panel.go"


def paired(left,right):
    src=FILES[PANEL].replace('emit(', 'canvas.emit(')
    def side(code):
        files={**FILES,FRAME:FILES[FRAME].replace('    paint(saved)',code),PANEL:src}
        return {k:v.encode() for k,v in files.items()}
    hit=[record(PANEL,src,"canvas.emit(title)")]
    return review(side(left),side(right),hit,before_records=hit,whole_match=True,
              facts=LANGUAGE,contract=dict(OPEN,selection="sequence",receiver="qualified",joins="paths",
              conditions="linked",storage="accumulators",writes="local"),align_text_origins=True)


class AccumulatorPaths(TestCase):
    def test_linked_paths_in_six_more_grammars(self):
        for files,panel in panels():
            with self.subTest(panel=panel):
                r = observe(files,SOURCES,panel)[0]
                self.assertEqual(r["comparison"],"parameter-component",r.get("reasons"))
                for value,expected in (("tone","present"),('"blue"',"absent")):
                    data = {k:s.replace("(tone)","("+value+")").encode() if k.endswith(".go")
                            else s.replace(".push(tone)",".push("+value+")").replace(
                                ".append(tone)",".append("+value+")").encode() for k,s in files.items()}
                    options = dict(OPEN,storage="accumulators",writes="local",conditions="linked",joins="paths")
                    report = review(None,data,[record(panel,files[panel],"title")],whole_match=True,
                                    facts=LANGUAGE,contract=options)
                    fact = report["items"][0]["after"]["facts"][LANGUAGE]
                    self.assertEqual(fact["comparison"],expected,fact["reasons"])
                    self.assertEqual(bool(select(report,"argument-language")[0]),expected=="present")

    def test_go_package_import_alias_and_conflicts(self):
        files,panel = list(panels())[-1]
        board = "art/board.go"
        def source(imp,qualifier="caption",extra=""):
            body = files[board].replace('import "strings"',imp).replace("strings.Builder",qualifier+".Builder")
            return {**files,board:body+"\n"+extra}
        for declaration in ('import caption "strings"','import (caption "strings")'):
            self.assertEqual(observe(source(declaration),LANGUAGE,panel)[0]["comparison"],"present")
        for data in (source('import caption "ink"'),source('import _ "strings"'),
                     source('import caption "strings"',extra="func caption() {}"),
                     source('import caption "strings"',"alias")):
            f,queued = observe(data,LANGUAGE,panel)
            self.assertEqual((f["comparison"],queued),("unknown",True))

    def test_cross_file_rewrite_and_changed_order(self):
        for edited,expected in (('    paint("ink"+tone)',"equal"),
                                ('    paint(tone+"ink")',"changed"),
                                ('    paint(saved+"!")',"changed"),
                                ('    brush.append("later")\n    paint(saved)',"equal"),
                                ('    if tone == "night":\n        paint(saved)',"changed")):
            r = paired("    paint(saved)",edited)
            self.assertEqual(r["items"][0]["textDelta"]["comparison"],expected)
            self.assertEqual(bool(select(r,"text-change")[0]),expected!="equal")

    def test_local_writer_and_empty_join(self):
        src = FILES[FRAME].replace("def border(tone):",
            "def stroke(out, text):\n    out.append(text)\ndef border(tone):")
        src = src.replace("brush.append(tone)","stroke(brush, tone)")
        for value,expected in (("tone","present"),('"rose"',"absent")):
            data = {**FILES,FRAME:src.replace("stroke(brush, tone)","stroke(brush, "+value+")")}
            f,queued = observe(data,LANGUAGE)
            self.assertEqual(f["comparison"],expected,f.get("reasons"))
            self.assertEqual(queued,expected=="present")
            node, = [n for n in f["nodes"] if n["kind"]=="text-join"]
            self.assertEqual(node["storageEvents"][-1]["path"][0]["target"]["file"],FRAME)
        r = paired('    blank = []\n    paint("".join(blank))','    paint("")')
        self.assertEqual(r["items"][0]["textDelta"]["comparison"],"equal")

    def test_a_rebound_alias_does_not_change_the_old_identity(self):
        frame = FILES[FRAME].replace("    brush.append","    brush = []\n    brush.append")
        f,queued = observe({**FILES,FRAME:frame},LANGUAGE)
        self.assertEqual((f["comparison"],queued),("absent",False))

    def test_proof_rejects_wrong_receiver_broken_edge_and_foreign_event(self):
        data = {path:body.replace('brush.append(tone)','brush.append("rose")').encode()
                for path,body in FILES.items()}
        r = review(None,data,[record(PANEL,FILES[PANEL],"title")],whole_match=True,facts=LANGUAGE,
                   contract=dict(OPEN,storage="accumulators",writes="local"))
        self.assertFalse(select(r,"argument-language")[0])
        for defect in ("identity","site","count","writes"):
            bad = deepcopy(r)
            f = bad["items"][0]["after"]["facts"][LANGUAGE]
            n, = [r for r in f["nodes"] if r["kind"]=="text-join"]
            events = n["storageEvents"]
            if defect=="identity":
                n["identity"] = 3
            elif defect=="site":
                events[0]["site"]["file"] = PANEL
            elif defect=="count":
                events[-1]["count"] = 0
            else:
                del f["writes"]
            n["storageTag"] = digest([n["identity"],n["site"],events])
            f["linkTag"] = tag(f)
            self.assertTrue(select(bad,"argument-language")[0],defect)

    def test_direct_java_join_in_a_resolved_qualified_call(self):
        files,panel = next(panels())
        board = "art/Board.java"
        src = files[board].replace("String saved = parts.toString();","").replace(
            "Panel.paint(saved)","Panel.paint(parts.toString())")
        f,queued = observe({**files,board:src},LANGUAGE,panel)
        self.assertEqual((f["comparison"],queued),("present",True),f["reasons"])
        f,queued = observe({**files,board:src.replace("brush.append(tone);","")},LANGUAGE,panel)
        self.assertEqual((f["comparison"],queued),("absent",False),f["reasons"])
