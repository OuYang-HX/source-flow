import unittest

from jstring import Inspector, Request


def result(body, text="fir", imports='import "path"', *, helper="", enabled=True):
    data = ("package gallery\n" + imports + "\n" + helper + "\nfunc paint(day bool){\n"
            + body + "\ndraw(label)\n}\n").encode()
    selected = data.rindex(b"label)")
    exact = dict(kind="allow", case="exact", words=[text])
    options = dict(actual=exact, expected=exact, relation="different")
    if enabled:
        options["transforms"] = "literal"
    request = Request("Sheet.go", selected, selected+5, "text_acceptance", options)
    decision = Inspector({"Sheet.go": data}).decide(request)
    return decision.reason.value, decision.answer["facts"]["text_acceptance"]


class PathCalls(unittest.TestCase):
    def rows(self, expected, *args, **kwargs):
        reason, facts = result(*args, **kwargs)
        self.assertEqual(reason, "solved", facts)
        self.assertTrue(facts["complete"])
        self.assertEqual(facts["actualRows"], expected)
        self.assertFalse(facts["excluded"])

    def refused(self, *args, reason="unsupported", **kwargs):
        state, facts = result(*args, **kwargs)
        self.assertEqual(state, reason, facts)
        self.assertFalse(facts["complete"])

    def test_clean_join_and_bool_return(self):
        self.rows([1], 'label := "red"; if day { label = "/green" }\n'
                  'if path.IsAbs(label) { label = build(label) }', '/green/fir',
                  'import ("path"; "strings")',
                  helper='func build(s string) string { return path.Join(s, "leaf", "..", strings.TrimSpace(" fir ")) }')

    def test_split_keeps_both_components_on_the_same_row(self):
        body = ('label := "red/cloud"; if day { label = "blue/星" }\n'
                'head, tail := path.Split(label)\nlabel = tail + "-" + head')
        self.rows([1], body, "星-blue/")
        self.rows([0], body, "cloud-red/")
        self.rows([], body, "星-red/")
        self.rows([0,1], 'a,b := "",""; a,b = path.Split("x/y"); label := b + a', "yx/")

    def test_rhs_values_precede_all_writes(self):
        src = 'a,b := "sky","fir"; if day { a,b = b,a }; label := a+b'
        self.rows([1], src, "firsky", "")
        self.rows([0], src, "skyfir", "")
        self.rows([], src, "firfir", "")
        self.rows([1], 'a, b, c := day,"sky","fir"; a,b,c = !a,c,b; label := b; if a { label = c }',
                  "fir", "")

    def test_scope_and_type(self):
        for stmt in ('a,a := "x","y"', 'a,_ := "x","y"', 'a,b := "x"',
                     'a,b,c := path.Split("x/y")', 'a := path.Split("x/y")',
                     'a,b := "x","y"; a,a = b,a', 'a := "x"; a,b := "y","z"',
                     'a,b := day,"y"; if day && !day { a,b = b,a }',
                     'a,b := "a","b"; a,b = "x",path.Split("x/z")',
                     'a,b := "x","y"; b,c = "z",a'):
            with self.subTest(stmt=stmt):
                self.refused(stmt+'; label := "fir"')
        self.refused('a,b,c,d,e,f,g,h,i := "1","2","3","4","5","6","7","8","9"; label := a',
                     reason="exhausted")

    def test_imports_and_calls(self):
        src = 'label := path.Base("tree/fir")'
        for imported in ('', 'import path "gallery/shapes"', 'import "path/filepath"',
                         'import alt "path"', 'import ("path"; path "gallery/shapes")'):
            with self.subTest(imported=imported):
                self.refused(src, imports=imported)
        self.refused('path := "x"; '+src)
        self.refused('label := strings.TrimSpace(path.Base("tree/fir"))')
        self.refused('label := path.Unknown("x")')
        self.refused('label := path.Join("a","b","c","d","e","f","g","h","i")')
        self.refused(src, enabled=False)
        self.refused('a,b := "x","y"; label := a+b', imports="", enabled=False)
