"""Observe only supplied files. Helper or caller edits can leave the hit unchanged."""
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.text_links import tag
from tests.test_linked_text_imports import drawing, EXTENSIONS, FACT, OPTIONS
from tests.test_linked_text_java import FILES, LABELS, VIEW, TERM
from tests.test_review_contract import record


GO = {"art/board.go":'package art\nfunc draw(){ paint("rose") }',
      "art/panel.go":'package art\nfunc paint(title string){ emit(badge(title)) }',
      "art/ribbon.go":'package art\nfunc badge(word string) string { return "r-" + word }'}


def pair(files,other,path,term):
    row = record(path,files[path],term)
    return review({k:v.encode() for k,v in files.items()},{k:v.encode() for k,v in other.items()},
                  [row],before_records=[row],captures="X",facts=FACT,contract=OPTIONS,
                  align_text_origins=True)


class LinkedTextReview(TestCase):
    def test_upstream_only_change_in_seven_syntaxes(self):
        rows = [(FILES,VIEW,TERM,LABELS,'"ink"')]
        for ext in (*EXTENSIONS,"go"):
            files = GO if ext=="go" else drawing(ext)
            rows.append((files,"art/panel."+ext,"badge(title)","art/ribbon."+ext,'"r-"'))
        for files,path,term,helper,old in rows:
            with self.subTest(path=path):
                good = pair(files,files,path,term)
                self.assertFalse(select(good,"text-change")[0])
                other = dict(files)
                other[helper] = other[helper].replace(old,'"alternate-ribbon"')
                updated = pair(files,other,path,term)
                self.assertEqual(updated["items"][0]["textDelta"]["comparison"],"changed")
                self.assertTrue(select(updated,"text-change")[0])
                detail = context_json(updated,queue="text-change").decode()
                self.assertIn(helper,detail)
                self.assertNotIn("alternate-ribbon",detail)

    def test_cross_file_nested_call_frames_follow_the_correct_owner(self):
        files = drawing("py")
        files["art/ribbon.py"] = ('from brush import shade\ndef badge(word: str) -> str:\n'
                                   '    name = shade(word)\n    return "r-" + name\n')
        files["art/brush.py"] = 'def shade(label: str) -> str:\n    return label + "!"\n'
        page = pair(files,files,"art/panel.py","badge(title)")
        self.assertFalse(select(page,"text-change")[0])
        f = page["items"][0]["after"]["facts"][FACT]
        targets = [(n["site"]["file"],n["target"]["file"]) for n in f["nodes"] if n["kind"]=="call-return"]
        self.assertEqual(targets,[("art/panel.py","art/ribbon.py"),("art/ribbon.py","art/brush.py")])

    def test_reassigned_file_or_frame_is_not_a_closed_proof(self):
        page = pair(FILES,FILES,VIEW,TERM)
        for k in ("formal","argument","frame"):
            bad = deepcopy(page)
            f = bad["items"][0]["after"]["facts"][FACT]
            row = next(n for n in f["nodes"] if n["kind"]=="return-argument")
            if k=="frame":
                row[k] = row["id"]
            else:
                row[k]["file"] = "different.java"
            f["linkTag"] = tag(f)
            self.assertTrue(select(bad,"text-change")[0],k)

    def test_incompatible_linkage_and_partial_imports_stay_open(self):
        source = drawing("py")
        path,term = "art/panel.py","badge(title)"
        start = source[path].index(term)
        def ask(files,**options):
            req = Request(path,start,start+len(term),FACT,dict(OPTIONS,**options))
            return Inspector(files).decide(req)
        for wrong in (dict(linkage="directory"),dict(boundary="function"),dict(returns="locals"),
                      dict(resolution="direct-names"),dict(storage="accumulators")):
            self.assertEqual(ask(source,**wrong).reason.value,"invalid_input")
        del source["art/board.py"]
        self.assertEqual(ask(source).answer["facts"][FACT]["comparison"],"parameter-component")
        del source["art/ribbon.py"]
        self.assertEqual(ask(source).reason.value,"unsupported")
