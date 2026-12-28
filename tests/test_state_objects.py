"""Scoped field lifetimes and call effects on plain UI data."""
import json
import unittest

from jstring import Inspector


def query(text, token, *, ext="java", helper=None, mode="state"):
    file = "View." + ext
    raw = token.encode()
    pos = text.encode().rindex(raw)
    return Inspector({file: text, **(helper or {})}).at(file, pos, pos + len(raw), facts=mode)["facts"][mode]


def java(body, token="row.width", *, helpers="", cls="class Row {int width; Row child;}",
         params="boolean flag", mode="state"):
    return query(cls + "class View {" + helpers + "static int render(" + params + "){" + body + "}}",
                 token, mode=mode)


class StateObjectsTests(unittest.TestCase):
    def known(self, item, value):
        self.assertTrue(item["complete"], item)
        self.assertEqual(type(item["value"]), type(value))
        self.assertEqual(item["value"], value)

    def unknown(self, item):
        self.assertFalse(item["complete"], item)
        self.assertNotIn("value", item)
        self.assertTrue(item["reasons"])

    def test_plain_alias_and_rebinding(self):
        src = "Row row=new Row();Row alias=row;alias.width=7;alias=new Row();alias.width=4;return row.width;"
        item = java(src)
        self.known(item, 7)
        self.assertTrue({"field", "field-write", "allocation", "definition"} <=
                        {p["role"] for p in item["evidence"]})
        self.assertNotIn("width", json.dumps(item))
        self.known(java("Row row=new Row();row.child=new Row();Row b=row.child;"
                        "b.width=11;return row.child.width;", "row.child.width"), 11)

    def test_argument_write_and_may_alias_invalidation(self):
        self.known(java("Row b=row;b.width=7;return row.width;", params="Row row"), 7)
        self.unknown(java("row.width=7;other.width=4;return row.width;", params="Row row,Row other"))
        self.known(java("row.width=7;other.width=4;row.width=3;return row.width;",
                        params="Row row,Row other"), 3)
        self.unknown(java("row.width=7;paint(row);return row.width;", params="Row row"))

    def test_uncertain_alias_never_overwrites_a_local_proof(self):
        source = ("Row row=new Row(); Row other=new Row();row.width=1;other.width=2;"
                  "Row alias=flag?row:other;alias.width=3;return row.width;")
        self.unknown(java(source))
        self.known(java(source.replace("flag?row:other", "flag?row:row")), 3)
        self.unknown(java("Row row=new Row(); if(flag)row.width=7;return row.width;"))
        self.known(java("Row row=new Row(); if(flag)row.width=7;else row.width=8;return row.width;"), [7, 8])

    def test_static_volatile_unknown_conversion_and_hiding(self):
        src = "Row row=new Row(); Row b=new Row();row.width=3;b.width=7;return row.width;"
        for field in ["static int", "volatile int", "byte", "short", "double"]:
            with self.subTest(field=field):
                self.unknown(java(src, cls="class Row {" + field + " width;}"))
        self.unknown(java(src, cls=""))
        self.unknown(java(src, cls="class Base {int width;} class Row extends Base {int width;}"))

    def test_field_stored_by_two_helpers_and_alias_return(self):
        helpers = """static Row same(Row a) {return a;}
                     static void set(Row a,int n){a.width=n+1;}
                     static void resize(Row a,int n){set(a,n);}"""
        item = java("Row row=new Row();Row mirror=same(row);int k=3;k+=2;resize(mirror,k);"
                    "return row.width;", helpers=helpers)
        self.known(item, 6)
        self.assertEqual(sum(e["role"] == "callee" for e in item["evidence"]), 3)
        self.known(java("Row row=new Row();resize(row,7);resize(row,9);return row.width;", helpers=helpers), 10)

    def test_factory_allocations_are_distinct_and_repeated_sites_are_not_strong(self):
        make = "static Row make(int k){Row x=new Row();x.width=k;return x;}"
        self.known(java("Row row=make(7);Row other=make(5);other.width=4;return row.width;", helpers=make), 7)
        self.unknown(java("Row row=make(7);while(flag){row=make(3);}return row.width;", helpers=make))

    def test_other_files_and_unknown_calls(self):
        deps = {"Row.java": "class Row {int width;}",
                "Layout.java": "class Layout {static void resize(Row x){x.width=11;}}"}
        src = "class View{ static int render(){Row row=new Row();Layout.resize(row);return row.width;} }"
        item = query(src, "row.width", helper=deps)
        self.known(item, 11)
        self.assertEqual({s["file"] for s in item["evidence"]}, {"Row.java", "Layout.java", "View.java"})
        for replacement in ["void resize(Row x){draw(x);}", "void resize(Row x){resize(x);}"]:
            unknown = {**deps, "Layout.java": "class Layout {static " + replacement + "}"}
            self.unknown(query(src.replace("Layout.resize", "row.width=3;Layout.resize"), "row.width",
                               helper=unknown))

    def test_snapshot_call_summary_preserves_at_call_values(self):
        src = """from metrics import span
def draw():
    n=2
    n+=1
    old=span(n)
    n=4
    return old+span(n)
"""
        deps = {"metrics.py": "def span(n):\n    m=n\n    m+=1\n    return m"}
        item = query(src, "old+span(n)", ext="py", helper=deps)
        self.known(item, 9)
        self.assertEqual(sum(p["role"] == "call" for p in item["evidence"]), 2)
        self.assertEqual(sum(p["role"] == "callee" for p in item["evidence"]), 1)

    def test_scalar_and_boolean_return_choices(self):
        self.known(java("int k=2;k++;return size(k);", "size(k)",
                        helpers="static int size(int n){return n+1;} static int size(int n,int m){return n+m;}"), 4)
        self.known(java("return pick(flag);", "pick(flag)",
                        helpers="static int pick(boolean b){if(b)return 5;return 5;}"), 5)
        self.known(java("return pick(flag);", "pick(flag)",
                        helpers="static int pick(boolean b){if(b)return 5;return 7;}"), [5, 7])
        self.unknown(java("return pick(1);", "pick(1)", helpers="static int pick(int n){return pick(n);}"))

    def test_python_and_js_container_aliases_do_not_keep_stale_contents(self):
        script = """def draw():
    widths=[1]
    other=widths
    other.append(3)
    saved=other.pop()
    return saved+len(widths)
"""
        self.known(query(script, "saved+len(widths)", ext="py"), 4)
        script = script.replace("other.append(3)\n    saved=other.pop()", "other+=[4]")
        self.unknown(query(script.replace("saved+", ""), "len(widths)", ext="py"))
        js = "function f(){let xs=[3];let ys=xs; ys.push(4);return xs[1]+xs.length;}"
        self.known(query(js, "xs[1]+xs.length", ext="js"), 6)
        self.known(query(js.replace("ys.push(4);", "ys.push(5);ys[1]=3;"), "xs[1]+xs.length", ext="ts"), 5)
        self.unknown(query(js.replace("ys.push(4);", "ys[unknown]=8;"), "xs[1]+xs.length", ext="ts"))

    def test_unknown_properties_and_unsupported_list_updates(self):
        script = """def draw(key):
    dims={"width":3}
    dims[key]=7
    return dims["width"]"""
        self.unknown(query(script, 'dims["width"]', ext="py"))
        self.known(query(script.replace("dims[key]", 'dims["width"]'), 'dims["width"]', ext="py"), 7)
        self.unknown(query("function draw(){let a=[2,3];a.length=0;return a[0];}", "a[0]", ext="js"))
        self.unknown(query("function draw(){let a=[2,3];a.sort();return a[0];}", "a[0]", ext="js"))

    def test_shape_budget_and_fixed_indices(self):
        js = "function f(){let a=[" + ",".join(map(str, range(65))) + "];return a[3];}"
        self.unknown(query(js, "a[3]", ext="js"))
        self.known(java("int[] a={2,4};int i=0;i++;a[i]=9;return a[1];", "a[1]"), 9)
        self.unknown(java("byte[] a={2,4};a[1]=9;return a[1];", "a[1]"))
        self.known(query("package v\nfunc draw()int{a:=[]int{1,3};b:=a;b[1]=4;return a[1]}",
                         "a[1]", ext="go"), 4)
