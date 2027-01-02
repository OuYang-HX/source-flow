"""Cross-file append order, constant origins and PR replay."""
from copy import deepcopy
import json
from unittest import TestCase

from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.shape_schema import digest
from jstring.text_links import tag
from tests.test_review_contract import record
from tests.test_snapshot_writers import FRAME,LANGUAGE,OPEN,PANEL,PYTHON,SOURCES,TEXT,WRITER


TINT = "art/tint.py"
SOURCES_MAP = {**PYTHON,WRITER:"""from tint import stroke
def put(dst, value):
    alias = dst
    stroke(alias, "red" + value)
""",TINT:"""def stroke(dst, v):
    dst.append("blue")
    dst.append(v)
"""}
SOURCES_MAP[PANEL] = SOURCES_MAP[PANEL].replace("emit(","canvas.emit(")
CALL = "canvas.emit(title)"


def page(before,after=None,*,fact=LANGUAGE):
    opts = dict(OPEN,receiver="qualified",selection="sequence",conditions="linked",joins="paths")
    if fact==SOURCES:
        opts = dict(TEXT,receiver="qualified")
    opts.update(storage="accumulators",writes="snapshot")
    hit = [record(PANEL,before[PANEL],CALL if fact==LANGUAGE else "title")]
    def data(files):
        return {k:v.encode() for k,v in files.items()}
    pair = after is not None
    return review(data(before) if pair else None,data(after or before),hit,
                  before_records=hit if pair else None,whole_match=True,facts=fact,
                  contract=opts,align_text_origins=pair)


def closed():
    frame = SOURCES_MAP[FRAME].replace("put(brush, tone)",'put(brush, "gold")')
    return {**SOURCES_MAP,FRAME:frame}


class WriterEvidence(TestCase):
    def test_constants_keep_their_file_and_line_in_the_path(self):
        r = page(SOURCES_MAP)
        fact = r["items"][0]["after"]["facts"][LANGUAGE]
        leaves = [(n["site"]["file"],n["site"]["line"]) for n in fact["nodes"] if n["kind"]=="literal"]
        self.assertEqual(leaves,[(FRAME,4),(TINT,2),(WRITER,4)])
        context = json.loads(context_json(r,queue="argument-language"))
        info = context["items"][0]["after"]["facts"][LANGUAGE]
        self.assertEqual((info["writes"],info["writerEvents"]),("snapshot",2))
        self.assertEqual([(n["sourceFile"],n["targetFile"]) for n in info["writerSites"]],
                         [(FRAME,WRITER),(WRITER,TINT),(WRITER,TINT)])
        for word in ("red","blue"):
            self.assertNotIn('"'+word+'"',json.dumps(info))

    def test_same_symbols_reordered_across_helpers(self):
        for body,answer in (('    dst.append("blue" + v)',"equal"),
                            ('    dst.append(v + "blue")',"changed")):
            after = {**SOURCES_MAP,TINT:"def stroke(dst, v):\n"+body+"\n"}
            r = page(SOURCES_MAP,after)
            self.assertEqual(r["items"][0]["textDelta"]["comparison"],answer)
            self.assertEqual(bool(select(r,"text-change")[0]),answer!="equal")

    def test_closed_graph_comparison_also_uses_remote_literal_tokens(self):
        data = closed()
        changed = {**data,TINT:data[TINT].replace("blue","cyan")}
        r = page(data,changed,fact=SOURCES)
        self.assertEqual(r["items"][0]["textDelta"]["comparison"],"changed")
        self.assertTrue(select(r,"text-change")[0])
        self.assertFalse(select(page(data,data,fact=SOURCES),"text-change")[0])

    def test_spliced_foreign_literals_or_reversed_paths_cannot_defer(self):
        original = page(closed())
        self.assertFalse(select(original,"argument-language")[0])
        for defect in ("operator","literal","wrong-step","boolean","reverse","recursive","foreign"):
            bad = deepcopy(original)
            f = bad["items"][0]["after"]["facts"][LANGUAGE]
            n, = [n for n in f["nodes"] if n["kind"]=="text-join"]
            events = n["storageEvents"]
            first,last = events[-2:]
            chain = first["path"]
            if defect=="operator":
                chain[1]["operation"]["file"] = FRAME
            elif defect=="literal":
                f["nodes"][n["edges"][1]["to"]]["site"]["file"] = WRITER
            elif defect=="wrong-step":
                last["termOwners"][0] = 2
            elif defect=="boolean":
                last["termOwners"][0] = True
            elif defect=="reverse":
                events[-2:] = [last,first]
            elif defect=="recursive":
                chain[0] = chain[1]
            else:
                last["termOwners"][-1] = 2
            n["storageTag"] = digest([n["identity"],n["site"],events])
            f["linkTag"] = tag(f)
            self.assertTrue(select(bad,"argument-language")[0],defect)

    def test_local_scope_cannot_infer_imported_mutations(self):
        from tests.test_linked_accumulators import observe
        for fact in (SOURCES,LANGUAGE):
            f,queued = observe(PYTHON,fact)
            self.assertEqual((f["comparison"],queued),("unknown",True))

    def test_recursion_and_unmodelled_references_stay_open(self):
        for body in ("put(dst, value)","dst.reverse()","outside.store(dst)","value.append(dst)"):
            r = page({**SOURCES_MAP,WRITER:"def put(dst, value):\n    "+body+"\n"})
            self.assertEqual(r["items"][0]["after"]["facts"][LANGUAGE]["comparison"],"unknown",body)
            self.assertTrue(select(r,"argument-language")[0])
