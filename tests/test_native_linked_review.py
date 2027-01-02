"""Retain changed labels and missing cross-file definitions on review."""
from unittest import TestCase

from jstring.review_queue import select
from tests.test_linked_text_c import drawing
from tests.test_linked_text_review import pair
from tests.test_linked_text_rust import BADGE, DRAW, LIB, RIBBON, SOURCE, TERM


class NativeLinkedReview(TestCase):
    def test_returning_a_different_literal_changes_only_the_helper(self):
        rows = [(LIB,TERM,RIBBON,{LIB:SOURCE+DRAW,RIBBON:BADGE},"{ word }",'{ "green" }')]
        for ext in ("c","cpp"):
            rows.append(("art/panel."+ext,"badge(title)","art/ribbon."+ext,drawing(ext),
                         "= word;",'= "green";'))
        for path,term,target,before,old,new in rows:
            with self.subTest(path=path):
                equal = pair(before,before,path,term)
                self.assertFalse(select(equal,"text-change")[0])
                after = {**before,target:before[target].replace(old,new)}
                edited = pair(before,after,path,term)
                self.assertEqual(edited["items"][0]["textDelta"]["comparison"],"changed")
                self.assertTrue(select(edited,"text-change")[0])
                del after[target]
                missing = pair(before,after,path,term)
                self.assertEqual(missing["items"][0]["textDelta"]["comparison"],"unknown")
                self.assertTrue(select(missing,"text-change")[0])

    def test_private_forwarding_does_not_escape_a_unit(self):
        for ext in ("c","cpp"):
            src = drawing(ext,header=False)
            key = "art/ribbon."+ext
            src[key] = ('static const char *local(const char *s){return s;}\n'
                        'const char *badge(const char *word){return local(word);}')
            report = pair(src,src,"art/panel."+ext,"badge(title)")
            self.assertFalse(select(report,"text-change")[0])
            src["art/panel."+ext] = "const char *local(const char *s);\n" + src["art/panel."+ext].replace(
                "badge(title)","local(title)")
            bad = pair(src,src,"art/panel."+ext,"local(title)")
            self.assertTrue(select(bad,"text-change")[0])
