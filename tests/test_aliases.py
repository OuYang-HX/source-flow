"""Object identity, mutation visibility and conservative call effects on UI examples."""
import json
import unittest

from jstring import Inspector
from jstring.aliases import AliasIndex
from jstring.direct_calls import DirectCalls
from jstring.structure import enclosing


def inspect(files, marker, *, unit=True, inspector=None):
    if isinstance(files, str):
        files = {"ui.py": files}
    file = next(iter(files))
    source = files[file].encode()
    pos = source.index(marker.encode())
    inspector = inspector or Inspector(files)
    node = inspector.evaluator.node_at(file, source[:pos].count(b"\n") + 1,
                                       len(source[:pos].split(b"\n")[-1].decode()) + 1)
    if unit:
        node = enclosing(node)
    return inspector.at(file, *node.byte_range, facts="aliases")["facts"]["aliases"]


def pairs(fact):
    names = [v["name"] for v in fact["variables"]]
    return {(names[p["left"]], names[p["right"]]): p["relation"] for p in fact["pairs"]}


class AliasTests(unittest.TestCase):
    def complete(self, files, marker="render", **kwargs):
        result = inspect(files, marker, **kwargs)
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["reasons"], [])
        self.assertEqual(json.loads(json.dumps(result)), result)
        return result

    def test_direct_copy_and_mutation_across_languages(self):
        scripts = {
            "View.java": ("class View { Row render() { Row a = new Row(); Row b = a; "
                          "b.width = 3; return a; } }"),
            "ui.py": "def render():\n    a = {}\n    b = a\n    b['width'] = 3\n    return a\n",
            "ui.go": "package ui\nfunc render() *Row { a := &Row{}; b := a; b.width = 3; return a }",
            **{"ui." + ext: "function render() { const a = {}; const b = a; b.width = 3; return a; }"
               for ext in ("js", "ts", "tsx", "ets")},
        }
        for path, code in scripts.items():
            with self.subTest(path=path):
                result = self.complete({path: code})
                self.assertEqual(pairs(result), {("a", "b"): "must"})
                self.assertEqual(result["point"], "exit")
                self.assertTrue(result["effects"]["returnsFresh"])
                event, = result["mutations"]
                self.assertEqual((event["kind"], event["via"], event["affected"]), ("field", 1, [0, 1]))

    def test_snapshot_at_statement_rebind_and_ownership(self):
        src = """def render():
    a = {}
    b = a
    b['first'] = 2
    b = {}
    b['later'] = 4
    return a
"""
        inspector = Inspector({"ui.py": src})
        first = self.complete(src, "b['first']", unit=False, inspector=inspector)
        self.assertEqual((first["point"], first["selected"]), ("after-statement", 1))
        self.assertEqual(pairs(first), {("a", "b"): "must"})
        self.assertEqual(len(first["mutations"]), 1)
        first["mutations"][0]["affected"].clear()
        last = self.complete(src, inspector=inspector)
        self.assertFalse(last["pairs"])
        self.assertEqual([m["affected"] for m in last["mutations"]], [[0, 1], [1]])
        self.assertEqual(len(inspector._aliases._analyses), 1)

    def test_branch_join_early_return_and_dead_code(self):
        src = """def render(flag):
    a = {}
    b = a
    if flag:
        b = {}
        return b
    c = b
    return a
    c = {}
"""
        normal = self.complete(src, "c = b", unit=False)
        self.assertEqual(pairs(normal)["a", "b"], "must")
        self.assertEqual(pairs(normal)["b", "c"], "must")
        self.assertEqual(pairs(self.complete(src))["a", "b"], "may")
        self.assertFalse(inspect(src, "c = {}", unit=False)["complete"])
        fallthrough = self.complete(src.replace("        return b\n", ""))
        self.assertEqual(pairs(fallthrough)["a", "c"], "may")

    def test_loop_uses_weak_identities_and_terminates(self):
        src = """def render(flag):
    a = {}
    b = a
    while flag:
        b = {}
        b["next"] = a
    return b
"""
        fact = self.complete(src)
        self.assertEqual(pairs(fact)["a", "b"], "may")
        self.assertEqual(len(fact["mutations"]), 1)
        self.assertEqual(fact["mutations"][0]["affected"], [2])
        self.assertEqual(pairs(self.complete(src.replace("b = {}", "b = a")))["a", "b"], "must")

    def test_shadowing_uses_declaration_identity(self):
        src = {"view.ts": """function render() {
  const a = {};
  const b = a;
  {
    const a = {};
    a.inner = 1;
  }
  b.outer = 2;
  return a;
}"""}
        data = self.complete(src)
        self.assertEqual([v["name"] for v in data["variables"]], ["a", "b", "a"])
        self.assertEqual([m["affected"] for m in data["mutations"]], [[2], [0, 1]])
        self.assertFalse(data["variables"][2]["visible"])
        self.assertEqual(self.complete(src, "a.inner", unit=False)["selected"], 2)

    def test_parameter_effects_escape_and_compound_write(self):
        src = """def render(row, content):
    mirror = row
    mirror["content"] = content
    mirror["width"] += 1
    return row
"""
        result = self.complete(src)
        self.assertEqual(result["effects"], dict(reads=[0], writes=[0], escapes=[1], returns=[0], returnsMembers=[],
                                                 returnsFresh=False, returnsOther=False, returnsUnknown=False))
        self.assertEqual(pairs(result)["row", "content"], "may")
        self.assertEqual(pairs(result)["row", "mirror"], "must")
        self.assertNotIn("width", json.dumps(result))

    def test_cross_file_identity_and_snapshot_isolation(self):
        files = {
            "ui.py": "from helper import keep\ndef render():\n    a = {}\n    b = keep(a)\n    return b\n",
            "helper.py": "def keep(x):\n    return same(x)\ndef same(y):\n    return y\n",
        }
        ins = Inspector(files)
        fact = self.complete(files, inspector=ins)
        self.assertEqual(pairs(fact), {("a", "b"): "must"})
        self.assertEqual([(c["file"], c["line"]) for c in fact["calls"]],
                         [("helper.py", 1), ("helper.py", 3)])
        new = dict(files, **{"helper.py": files["helper.py"].replace("return y", "return {}")})
        self.assertEqual(pairs(self.complete(new, inspector=ins.updated(new))), {})
        self.assertEqual(pairs(self.complete(files, inspector=ins)), {("a", "b"): "must"})

    def test_repeated_factory_returns_distinct_objects(self):
        src = """def make():
    return {}

def render():
    a = make()
    b = make()
    return b
"""
        data = self.complete(src)
        self.assertEqual(pairs(data), {})
        self.assertEqual([o["kind"] for o in data["objects"]], ["call", "call"])
        self.assertEqual(len(data["calls"]), 1)

    def test_field_sensitive_updates_and_nested_return(self):
        src = """def make(item):
    return {"private-key": item, "other": []}

def set_child(parent, child):
    parent["private-key"] = child

def read_child(parent):
    return parent["private-key"]

def render():
    old = []
    new = []
    box = make(old)
    x = read_child(box)
    set_child(box, new)
    y = read_child(box)
    return box
"""
        result = self.complete(src)
        self.assertEqual(pairs(result), {("old", "x"): "must", ("new", "y"): "must"})
        self.assertNotIn("private-key", json.dumps(result))
        self.assertEqual(result["mutations"][0]["affected"], [2])
        other = self.complete(src.replace('parent["private-key"] = child', 'parent["other"] = child'))
        self.assertEqual(pairs(other)["old", "y"], "must")

    def test_callee_mutation_of_nested_object(self):
        src = """def grow(parent):
    parent["item"]["width"] = 4

def render():
    child = {}
    mirror = child
    row = {"item": child}
    grow(row)
    return row
"""
        data = self.complete(src)
        event, = data["mutations"]
        self.assertEqual((event["kind"], event["affected"]), ("call", [0, 1]))
        self.assertEqual(self.complete(src, "grow")["effects"]["writes"], [0])

    def test_store_conflict_same_actual_not_a_false_must(self):
        src = """def assign(p, q, x, y):
    p["item"] = x
    q["item"] = y

def render():
    box = {}
    a = {}
    b = {}
    assign(box, box, a, b)
    result = box["item"]
    return result
"""
        fact = self.complete(src)
        self.assertEqual(pairs(fact), {("b", "result"): "must"})
        self.assertEqual(fact["mutations"][0]["via"], 0)

    def test_opaque_call_forgets_reachable_fields_but_keeps_local_identity(self):
        src = """def render():
    old = {}
    child = {"data": old}
    row = {"item": child}
    mirror = row
    change(row)
    now = child["data"]
    return now
"""
        result = inspect(src, "render")
        self.assertFalse(result["complete"])
        self.assertEqual(pairs(result)["row", "mirror"], "must")
        self.assertEqual(pairs(result)["old", "now"], "may")
        self.assertTrue(result["effects"]["returnsUnknown"])
        self.assertEqual(result["mutations"][0]["affected"], [0, 1, 2, 3])

    def test_dynamic_key_invalidates_only_potential_targets(self):
        src = """def render(k):
    old = {}
    box = {"child": old}
    box[k] = {}
    now = box["child"]
    return now
"""
        result = inspect(src, "render")
        self.assertFalse(result["complete"])
        self.assertNotEqual(pairs(result).get(("old", "now")), "must")

    def test_direct_helpers_java_go_and_js(self):
        scripts = {
            "View.java": ("class View { static Row grow(Row r) { r.width = 3; return r; }"
                          " Row render() { Row a = new Row(); Row b = grow(a); return b; }}"),
            "ui.go": ("package ui\nfunc grow(r map[string]int) map[string]int { r[\"width\"]=3; return r }\n"
                      "func render() map[string]int { a:=map[string]int{}; b:=grow(a); return b }"),
            **{"ui." + ext: ("function grow(r){r.width=3;return r;} "
                              "function render(){const a={}; const b=grow(a); return b;}")
               for ext in ("js", "ts", "tsx", "ets")},
        }
        for name, code in scripts.items():
            with self.subTest(name=name):
                data = self.complete({name: code})
                self.assertEqual(pairs(data), {("a", "b"): "must"})
                self.assertEqual(data["mutations"][0]["kind"], "call")

    def test_unsupported_and_recursive_are_explicitly_incomplete(self):
        for source in (
            "def render(a):\n    return render(a)",
            "def render(a):\n    x, y = a\n    return y",
            "def render(a):\n    return a[key]",
            "def render(a):\n    if a:\n        return globals()",
            "def render(a):\n    try:\n        return a\n    finally:\n        pass",
            {"q.sql": "SELECT 2 AS render"},
        ):
            with self.subTest(source=source):
                result = inspect(source, "render")
                self.assertFalse(result["complete"])
                self.assertTrue(result["reasons"])

    def test_work_depth_call_and_object_limits_do_not_publish_partial_answers(self):
        src = """def identity(x):
    return x
def wrap(x):
    return identity(x)
def render():
    row = {}
    return wrap(row)
"""
        ins = Inspector({"ui.py": src})
        ev = ins.evaluator
        resolver = DirectCalls(ev)
        for limits in (dict(max_depth=1), dict(max_steps=3), dict(max_calls=1)):
            index = AliasIndex(ev, resolver, ins._unit, **limits)
            fn = enclosing(ev.node_at("ui.py", 5, 5))
            cold = index.describe("ui.py", fn)
            self.assertFalse(cold["complete"])
            self.assertNotIn("pairs", cold)
            index.describe("ui.py", enclosing(ev.node_at("ui.py", 3, 5)))
            self.assertEqual(cold, index.describe("ui.py", fn))
        huge = "def render():\n" + "".join(f"    row{i} = {{}}\n" for i in range(65))
        self.assertFalse(inspect(huge, "render")["complete"])

    def test_private_scratch_effects_do_not_mutate_the_caller(self):
        src = """def calculate():
    private = {}
    private["width"] = 4
    return 4
def render():
    a = {}
    b = a
    count = calculate()
    return b
"""
        data = self.complete(src)
        self.assertFalse(data["mutations"])
        self.assertEqual(len(data["objects"]), 1)
        self.assertEqual(pairs(data), {("a", "b"): "must"})

    def test_boolean_specialization_and_partial_field_replacement(self):
        src = """def change(box, flag):
    if flag:
        box["item"] = {}
    return box["item"]

def render(condition):
    original = {}
    box = {"item": original}
    keep = False
    before = change(box, keep)
    replacement = change(box, not keep)
    maybe = change(box, condition)
    return maybe
"""
        data = self.complete(src)
        self.assertEqual(pairs(data), {("original", "before"): "must", ("replacement", "maybe"): "may"})
        self.assertEqual(len(data["mutations"]), 2)
        self.assertEqual(data["mutations"][0]["line"], 11)

    def test_constant_branch_elimination_and_no_specialization_after_assignment(self):
        src = """def choose(first, second, pick):
    pick = False
    if pick:
        return first
    return second

def render():
    a = {}
    b = {}
    c = choose(a, b, True)
    if False:
        external(b)
    return c
"""
        data = self.complete(src)
        self.assertNotEqual(pairs(data).get(("a", "c")), "must")
        self.assertIn(pairs(data).get(("b", "c")), {"must", "may"})
        self.assertFalse(data["mutations"])

    def test_known_branch_propagates_through_forwarder_and_cache_contexts(self):
        src = """def choose(one, two, left):
    if left:
        return one
    return two
def wrap(flag, a, b):
    return choose(a, b, flag)
def render(unknown):
    a = {}
    b = {}
    left = wrap(True, a, b)
    right = wrap(False, a, b)
    either = wrap(unknown, a, b)
    return either
"""
        data = self.complete(src)
        result = pairs(data)
        self.assertEqual(result["a", "left"], "must")
        self.assertEqual(result["b", "right"], "must")
        self.assertEqual(result["a", "either"], "may")
        self.assertEqual(result["b", "either"], "may")
        self.assertNotIn(("a", "right"), result)
        self.assertNotIn(("b", "left"), result)

    def test_later_opaque_call_does_not_retroactively_mark_a_point_unknown(self):
        src = """def render():
    a = {}
    b = a
    change(a)
    return a
"""
        earlier = self.complete(src, "b = a", unit=False)
        self.assertEqual(pairs(earlier), {("a", "b"): "must"})
        self.assertFalse(earlier["mutations"])
        self.assertFalse(inspect(src, "render")["complete"])

    def test_read_through_array_matches_literal_initializer(self):
        files = {
            "View.java": "class View { Row render() { Row a=new Row(); Row[] list={a}; Row b=list[0]; return b; } }",
            "ui.py": "def render():\n a={}\n items=[a]\n b=items[0]\n return b",
            "ui.js": "function render(){const a={}; const items=[a]; const b=items[0]; return b;}",
            "ui.go": "package ui\nfunc render() *Row {a:=&Row{}; items:=[]*Row{a}; b:=items[0]; return b}",
        }
        for name, text in files.items():
            with self.subTest(name=name):
                result = self.complete({name: text})
                self.assertEqual(pairs(result), {("a", "b"): "must"})

    def test_unmodeled_key_effect_invalidates_previous_member_identity(self):
        src = """def render():
    old = {}
    box = {"item": old}
    other = {}
    other[choose(box)] = 1
    now = box["item"]
    return now
"""
        data = inspect(src, "render")
        self.assertFalse(data["complete"])
        self.assertNotEqual(pairs(data).get(("old", "now")), "must")

    def test_mismatched_snapshot_rejected_and_limits_checked(self):
        first = Inspector({"ui.py": "def render(): return {}"})
        second = Inspector({"ui.py": "def render(): return []"})
        with self.assertRaisesRegex(ValueError, "different snapshot"):
            AliasIndex(first.evaluator, DirectCalls(second.evaluator), first._unit)
        for key, value in (("max_steps", 0), ("max_depth", True), ("max_calls", 257)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                AliasIndex(first.evaluator, DirectCalls(first.evaluator), first._unit, **{key: value})
        index = AliasIndex(first.evaluator, DirectCalls(first.evaluator), first._unit)
        result = index.describe("ui.py", second.evaluator.root_of("ui.py"))
        self.assertFalse(result["complete"])

    def test_correlated_copies_after_a_join_and_identity_call(self):
        src = """def same(row):
    return row
def render(condition):
    if condition:
        a = []
    else:
        a = {}
    b = a
    c = same(a)
    d = c
    b = {}
    return d
"""
        data = self.complete(src)
        self.assertEqual(pairs(data), {("a", "c"): "must", ("a", "d"): "must", ("c", "d"): "must"})
        self.assertEqual(len(data["variables"][1]["objects"]), 2)

    def test_identical_possible_sets_are_not_proof_of_shared_identity(self):
        src = """def render(condition, second):
    one = {}
    two = {}
    if condition:
        a = one
        b = one
    else:
        a = two
        b = two
    if second:
        c = one
    else:
        c = two
    return b
"""
        data = self.complete(src)
        self.assertEqual(pairs(data)["a", "b"], "must")
        self.assertEqual(pairs(data)["a", "c"], "may")
        self.assertEqual(pairs(data)["b", "c"], "may")

    def test_distinguish_returned_member_and_show_argument_positions(self):
        src = """def choose(item, box):
    box["content"] = item
    return box
def unpack(box):
    return box["content"]
def render():
    outer = {}
    original = []
    filled = choose(original, outer)
    copy = unpack(filled)
    return copy
"""
        effects = self.complete(src, "unpack")["effects"]
        self.assertEqual((effects["returns"], effects["returnsMembers"]), ([], [0]))
        data = self.complete(src)
        first, second = data["callSites"]
        self.assertEqual((first["target"], second["target"]), (0, 1))
        self.assertEqual(first["inputs"], [dict(parameter=0, variable=1, objects=[1]),
                                           dict(parameter=1, variable=0, objects=[0])])
        self.assertEqual((first["writtenObjects"], first["resultObjects"]), ([0], [0]))
        self.assertEqual(second["resultObjects"], [1])
        self.assertNotIn("content", json.dumps(data))

    def test_explicit_scalar_fields_and_array_elements_are_not_reference_aliases(self):
        for path, code in [
            ("View.java", "class View { int render(Row a){int x=a.width; int y=a.width; return y;} }"),
            ("View.java", "class View { int render(int[] a){var x=a[0]; var y=a[0]; return y;} }"),
            ("ui.ts", "function render(a: Row): number {let x:number=a.n; let y:number=a.n; return y;}"),
            ("ui.go", 'package ui\nfunc render(a map[string]int) int {x:=a["n"]; y:=a["n"]; return y}'),
            ("ui.py", "def render(a: int, b: bool) -> int:\n x=a\n return x"),
        ]:
            with self.subTest(path=path, code=code):
                data = self.complete({path: code})
                self.assertEqual(data["pairs"], [])
                self.assertTrue(data["effects"]["returnsOther"])
                self.assertFalse(data["effects"]["returnsMembers"])

    def test_go_member_copies_require_reference_evidence(self):
        data = inspect({"ui.go": "package ui\nfunc render(r *Row) { a:=r.item; b:=r.item; a.width=3 }"},
                       "render")
        self.assertFalse(data["complete"])
        self.assertNotEqual(pairs(data).get(("a", "b")), "must")
        known = self.complete({"ui.go": "package ui\nfunc render(r []*Row) { a:=r[0]; b:=r[0]; a.width=3 }"})
        self.assertEqual(pairs(known)["a", "b"], "must")

    def test_choices_preserve_members_only_on_paths_where_the_object_exists(self):
        for name, source in [
            ("ui.py", """def render(flag):
    a = []
    b = []
    box = {"item": a} if flag else {"item": b}
    x = box["item"]
    return x
"""),
            ("ui.js", "function render(flag){let a={}, b={}; let box=flag?{item:a}:{item:b}; let x=box.item; return x;}"),
            ("ui.ts", "function render(flag:boolean){let a={}, b={}; let x=flag?a:b; return x;}"),
            ("View.java", "class View {Row render(boolean flag) {Row a=new Row(), b=new Row();"
                          "Row x=flag ? a : b; return x;}}"),
        ]:
            with self.subTest(name=name):
                data = self.complete({name: source})
                self.assertEqual(pairs(data), {("a", "x"): "may", ("b", "x"): "may"})

    def test_known_expression_arm_does_not_run_the_other_effects(self):
        source = """def select(row, keep):
    return row if keep else update(row)
def render():
    a = {}
    x = select(a, True)
    return x
"""
        result = self.complete(source)
        self.assertEqual(pairs(result), {("a", "x"): "must"})
        self.assertFalse(result["mutations"])
        self.assertFalse(inspect(source, "select")["complete"])

    def test_formal_sharing_is_specific_to_a_call_context(self):
        src = """def replace(left, right, new):
    left["child"] = new
    return right["child"]
def render():
    a = {}
    b = {}
    left = {"child": a}
    right = {"child": b}
    mirror = left
    x = replace(left, mirror, b)
    y = replace(left, right, a)
    return x
"""
        first = self.complete(src, "x = replace", unit=False)
        self.assertEqual(pairs(first)["b", "x"], "must")
        whole = self.complete(src)
        # The second call is not allowed to reuse the same-object summary.
        self.assertEqual(pairs(whole)["b", "y"], "must")
        self.assertNotIn(("a", "y"), pairs(whole))

    def test_compound_list_member_does_not_hide_mutation(self):
        src = """def render():
    row = []
    box = {"list": row}
    box["list"] += [2]
    return row
"""
        result = inspect(src, "render")
        self.assertFalse(result["complete"])
        self.assertTrue(any(0 in event["affected"] for event in result["mutations"]))

    def test_distinct_parent_context_does_not_assume_distinct_children(self):
        src = """def replace(left, right, new):
    left["item"]["child"] = new
    return right["item"]["child"]
def render():
    a = {}
    b = {}
    common = {"child": a}
    left = {"item": common}
    right = {"item": common}
    y = replace(left, right, b)
    return y
"""
        data = inspect(src, "render")
        self.assertNotEqual(pairs(data).get(("a", "y")), "must")
        self.assertTrue(not data["complete"] or pairs(data).get(("b", "y")) in {"may", "must"})

    def test_dynamic_join_cannot_reuse_an_earlier_sharing_partition(self):
        src = """def set_two(p, q, a, b):
    p["item"] = a
    q["item"] = b
def render(flag):
    left = {}
    right = left
    a = {}
    b = {}
    if flag:
        right = {}
        right["other"] = 1
    set_two(left, right, a, b)
    result = left["item"]
    return result
"""
        data = inspect(src, "render")
        self.assertNotEqual(pairs(data).get(("a", "result")), "must")
        self.assertNotEqual(pairs(data).get(("b", "result")), "must")
