"""Conditional typed construction, alias writes and opaque effects."""
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select
from tests.test_review_contract import record

FACT,QUEUE = "value_schema","value-schema"
ROLES = dict(object="makeMap",array="makeList",integer="scale",string="paint",boolean="mark",null="empty")
LAYOUT = dict(java="java-collections",go="go-composite",sql="sqlite-json",rs="pairs",cpp="counted",c="counted")
HEADER = dict(java="class Page{void plot(){",go="package app\nfunc plot(){\n",sql="SELECT ",
              rs="fn plot(){",c="void plot(void){",cpp="void plot(){")
END = dict(java=";}}",go="\n}",sql=";",rs=";}",c=";}",cpp=";}")


def make(ext,body,expected):
    src = HEADER[ext]+body+END[ext]
    opts = dict(index=0,schema={"const":expected},layout=LAYOUT[ext])
    if ext in ("rs","cpp","c"):
        opts["constructors"] = ROLES.copy()
    hit = record("Page."+ext,src,body[body.rindex("draw("):])
    return src,opts,hit


def inspect(ext,body,expected):
    src,opts,hit = make(ext,body,expected)
    report = review(None,{hit["file"]:src.encode()},[hit],whole_match=True,facts=FACT,contract=opts)
    return report,report["items"][0]["after"]["facts"][FACT]


class SourceLayouts(TestCase):
    def matches(self,ext,body,expected):
        report,f = inspect(ext,body,expected)
        self.assertEqual(f["comparison"],"absent",f.get("reasons"))
        self.assertFalse(select(report,QUEUE)[0])
        return f

    def retained(self,ext,body,expected=None):
        report,f = inspect(ext,body,expected)
        self.assertEqual(f["comparison"],"unknown")
        self.assertTrue(select(report,QUEUE)[0])

    def test_java_nested_heap_is_shared_after_insertion(self):
        code = ('var a=new java.util.ArrayList<Object>(); var box=new java.util.HashMap<String,Object>();'
                'a.add(4); box.put("x",a); var b=a; b.set(0,6); draw(box)')
        f = self.matches("java",code,{"x":[6]})
        self.assertEqual((f["bindings"],f["writes"]),(3,3))
        report,different = inspect("java",code,{"x":[4]})
        self.assertEqual(different["comparison"],"present")
        self.assertTrue(select(report,QUEUE)[0])

    def test_java_factory_identity_and_rebinding(self):
        self.matches("java",'draw(java.util.Map.of("p",List.of(true,3)))',{"p":[True,3]})
        self.matches("java",'draw(Collections.singletonMap("紙",null))',{"紙":None})
        self.matches("java",'var a=new HashMap<String,Object>(); var b=a; b=new HashMap<String,Object>();'
                     'b.put("x", "rose"); draw(a)',{})
        self.matches("java",'var a=new ArrayList<Object>(); a.add(1); a.clear(); draw(a)',[])
        self.matches("java",'var a=Map.of("k", 1); draw(a.get("k"))',1)

    def test_java_stop_before_invalid_mutation_or_unknown_effect(self):
        for src in ('var a=List.of(1); a.add(2); draw(a)', 'draw(Map.of("n",null))',
                    'draw(Map.of("k",1,"k",2))','var a=new ArrayList<Object>(); a.add(a); draw(a)',
                    'var a=new ArrayList<Object>(); refresh(a); draw(a)',
                    'var a=new ArrayList<Object>(); if(ok){a.add(2);} draw(a)',
                    'var a=new ArrayList<Object>(); a.set(1,2); draw(a)'):
            self.retained("java",src)

    def test_go_slice_and_map_alias_and_rebind(self):
        self.matches("go",'a := []any{1,2}\nb := a\nb[0] = 4\ndraw(a)',[4,2])
        self.matches("go",'a := map[string]any{"x":3}\nb := a\nb["x"] = nil\ndraw(a)',{"x":None})
        self.matches("go",'a := map[string]any{"x":3}\nb := a\nb = map[string]any{}\ndraw(a["x"])',3)

    def test_go_duplicate_keys_unmodeled_append_and_cycle(self):
        for src in ('draw(map[string]any{"x":1,"x":2})','a := []any{1}\na = append(a,2)\ndraw(a)',
                    'a := []any{nil}\na[0] = a\ndraw(a)', 'a := []any{}\na[0] = 4\ndraw(a)'):
            self.retained("go",src)

    def test_sqlite_json_value_and_sql_text_are_distinct(self):
        self.matches("sql","draw(JSON_OBJECT('hue',json_array('a''b',NULL,json('false'))))",
                     {"hue":["a'b",None,False]})
        self.matches("sql","draw(json_array('[1]',json_array(1)))",["[1]",[1]])
        for src in ("draw('[1]')","draw(json_object('x',1,'x',2))",
                    "draw(json_object('k',tone))","draw(mix('p'))"):
            self.retained("sql",src)

    def test_counted_constructor_is_caller_supplied(self):
        for ext in ("c","cpp"):
            self.matches(ext,'Item v = mark(1); draw(makeMap(1,"wash",makeList(2,v,empty())))',{"wash":[True,None]})
            self.retained(ext,'draw(makeMap(2,"x",scale(0)))')
            self.retained(ext,'draw(makeMap(2,"x",scale(0),"x",mark(1)))')
            self.retained(ext,'draw(unknown(7))')
        self.matches("rs",'let x=paint("ink"); draw(makeMap([("x",makeList([x,mark(true)]))]))',{"x":["ink",True]})
        self.retained("rs",'draw(makeList([scale(3); 3]))')

    def test_replay_checks_layout_and_assumptions(self):
        report,_ = inspect("java",'draw(Map.of("x",3))',{"x":3})
        for change in (dict(layout="pairs"),dict(layoutTag="a"*64),dict(bindings=True),dict(writes=-1),
                       dict(bindings=1),dict(writes=2)):
            new = deepcopy(report)
            new["items"][0]["after"]["facts"][FACT].update(change)
            self.assertTrue(select(new,QUEUE)[0])

    def test_contract_requires_all_distinct_builder_names(self):
        src,opts,hit = make("c","draw(empty())",None)
        path = hit["file"]
        inspector = Inspector({path:src})
        span = hit["range"]["byteOffset"]
        for invalid in (dict(opts,constructors={}),dict(opts,constructors=dict(ROLES,string="scale")),
                        dict(opts,layout="unknown"),dict(opts,layout="sqlite-json")):
            req = Request(path,span["start"],span["end"],FACT,invalid)
            self.assertEqual(inspector.decide(req).reason.value,"invalid_input")
