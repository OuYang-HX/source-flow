"""Palette rows reached through dictionary keys and ordinary object fields."""

from unittest import TestCase

from jstring import Inspector, Request
from tests.test_object_writes import FACT as WRITES, LOCAL, TERM
from tests.test_sharing_helpers import ARGS, CALL, FACT


def observe(source, ext="py", writes=False):
    path = "Page." + ext
    site, fact, options = (TERM, WRITES, LOCAL) if writes else (CALL, FACT, ARGS)
    start = source.encode().index(site.encode())
    req = Request(path, start, start + len(site), fact, options)
    return Inspector({path: source}).decide(req).answer["facts"][fact]


class SharingFields(TestCase):
    def test_dictionary_helper_mutation_and_rebinding(self):
        for action, expected in (("q['row'] = p['row']", "nested"), ("q = p", "separate")):
            with self.subTest(action=action):
                source = f"""def tint(p, q):
    {action}
def paint():
    a = {{'row': [1]}}
    b = {{'row': [2]}}
    tint(a,b)
    emit(a,b)
"""
                self.assertEqual(observe(source)["relation"], expected)

    def test_returned_dictionary_wraps_a_row_inside_a_list(self):
        source = """def frame(p):
    return {'tiles': [{'ink': p['row']}]}
def paint():
    a = {'row': [3]}
    b = frame(a)
    emit(a,b)
"""
        self.assertEqual(observe(source)["relation"], "nested")
        detached = source.replace(CALL, "b['tiles'][0]['ink'] = [3]\n    " + CALL)
        self.assertEqual(observe(detached)["relation"], "separate")

    def test_ecma_dot_and_literal_index_access_the_same_field(self):
        for ext in ("js", "ts", "tsx", "ets"):
            kind, void = ("", "") if ext == "js" else (": any", ": void")
            for action, expected in (('q.row = p["row"]', "nested"), ("q = p", "separate")):
                with self.subTest(ext=ext, action=action):
                    source = f"""function tint(p{kind}, q{kind}){void} {{ {action}; }}
function paint(){void} {{
    let a = {{row: [1]}};
    let b = {{"row": [2]}};
    tint(a,b);
    emit(a,b);
}}"""
                    self.assertEqual(observe(source, ext)["relation"], expected)

    def test_shallow_copies_keep_rows_until_replacement(self):
        for ext, source, replace in (
            ("py", "def paint():\n    a = {'row': [4]}\n    b = a.copy()\n    emit(a,b)\n",
             "b['row'] = [4]\n    "),
            ("js", "function paint() { let a = {row: [4]}; let b = {...a}; emit(a,b); }",
             'b["row"] = [4]; '),
        ):
            with self.subTest(ext=ext):
                self.assertEqual(observe(source, ext)["relation"], "nested")
                detached = source.replace(CALL, replace + CALL)
                self.assertEqual(observe(detached, ext)["relation"], "separate")

    def test_sealed_nested_row_edited_through_a_different_object(self):
        for shared, expected in ((True, "present"), (False, "absent")):
            for ext, source in (
                ("py", """def edit(p):
    p['tip'][0] = 7
def paint():
    row = [3]
    a = {'tiles': [{'ink': row}]}
    b = {'tip': row}
    seal(a)
    edit(b)
    emit(a)
"""),
                ("js", """function edit(p) { p["tip"][0] = 7; }
function paint() {
    let row = [3];
    let a = {tiles: [{ink: row}]};
    let b = {tip: row};
    seal(a);
    edit(b);
    emit(a);
}"""),
            ):
                with self.subTest(ext=ext, shared=shared):
                    if not shared:
                        source = source.replace(": row}", ": [3]}", 1)
                    self.assertEqual(observe(source, ext, writes=True)["comparison"], expected)

    def test_missing_or_dynamic_dictionary_keys(self):
        for key in ("'missing'", "name"):
            with self.subTest(key=key):
                param = "name" if key == "name" else ""
                source = (f"def paint({param}):\n    a = {{'row': [1]}}\n"
                          f"    b = a[{key}]\n    emit(a,b)\n")
                self.assertEqual(observe(source)["comparison"], "unknown")

    def test_unknown_object_reads_and_accessors(self):
        for obj, read in (("{row: [1]}", "a.missing"), ("{row: [1]}", "a[name]"),
                          ("{get row() { return [1]; }}", "a.row"),
                          ("{row: [1]}", "a.__proto__"), ("{row: [1]}", "a.constructor")):
            with self.subTest(obj=obj, read=read):
                param = "name" if read == "a[name]" else ""
                source = f"function paint({param}) {{ let a = {obj}; let b = {read}; emit(a,b); }}"
                self.assertEqual(observe(source, "js")["comparison"], "unknown")

    def test_new_field_appears_after_rhs_side_effects(self):
        src = """function fill(q,p) { q.extra = [9]; return p.row; }
function paint() {
    let a = {row:[1]};
    let b = {};
    b.ink = fill(b,a);
    b.extra = [8];
    emit(a,b);
}"""
        self.assertEqual(observe(src, "js")["relation"], "nested")
        self.assertEqual(observe(src.replace("b.extra = [8]", "b.ink = [8]"), "js")["relation"], "separate")

    def test_record_replay_hides_keys_and_uses_all_overrides(self):
        from jstring.review import review
        from jstring.review_queue import select
        from jstring.shape_schema import digest
        from tests.test_review_contract import record
        source = """def paint():
    a = {'azureBrush': [3]}
    b = {**a, 'azureBrush': [8]}
    emit(a,b)
"""
        data = review(None,{"Page.py":source.encode()},[record("Page.py",source,CALL)],
                      whole_match=True,contract=ARGS,facts=FACT)
        self.assertFalse(select(data,"object-sharing")[0])
        f = data["items"][0]["after"]["facts"][FACT]
        self.assertNotIn("azureBrush",str(f))
        f["helperTrace"]["steps"][1]["value"]["entries"].pop()
        f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
        self.assertTrue(select(data,"object-sharing")[0])

    def test_field_order_and_contents(self):
        from tests.test_object_comparison import ask, FACT as EQ
        for row, diff in (("{'ink':[2], 'row':[1]}", None),
                          ("{'row':[3], 'ink':[2]}", dict(path=[dict(field=0),0], reason="element")),
                          ("{'row':[1]}", dict(path=[dict(field=1)], reason="missing-field"))):
            f = ask(["a = {'row':[1], 'ink':[2]}", "b = "+row])["answer"]["facts"][EQ]
            self.assertEqual(f["firstDifference"],diff)
            self.assertEqual(f["contentsEqual"], diff is None)

    def test_cross_file_shape_lookup_uses_shared_key_ids(self):
        source = """from shade import join
def paint():
    a = {'one':[1], 'two':[2]}
    b = {'two':[1], 'one':[2]}
    join(a,b)
    b['one'] = [9]
    emit(a,b)
"""
        req = Request("art/page.py", source.index(CALL), source.index(CALL)+len(CALL), FACT,
                      dict(ARGS,helpers="snapshot"))
        for field, relation in (("one","separate"),("two","nested")):
            helper = "def join(src,dst):\n    dst['"+field+"'] = src['one']\n"
            f = Inspector({"art/page.py":source, "art/shade.py":helper}).decide(req).answer["facts"][FACT]
            self.assertEqual(f["relation"],relation)
